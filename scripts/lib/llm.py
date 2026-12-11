"""调模型:走本机已登录的 CLI,不需要单独的 API Key。两个引擎:

  codex   Codex CLI(`codex exec`)
  claude  Claude Code CLI(`claude -p`)

选引擎:PRICE1688_ENGINE 指定 > 在 Codex 会话里运行或装在 Codex 的 skills 目录 → codex > 其余 claude。
模型用环境变量覆盖:PRICE1688_MODEL(核对/搜索词)、PRICE1688_FACTS_MODEL(读标题,默认同上);
Codex 另有 PRICE1688_CODEX_EFFORT(推理强度)、PRICE1688_CODEX_USER_CONFIG=1(读用户 config.toml,自定义模型服务商才需要)。
换引擎/换模型前先跑 evals/run_eval.py,错放率变高就别换——新模型不一定在这个任务上更好。
"""
import json
import os
import re
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROMPTS = os.path.join(HERE, '..', 'prompts')
DEFAULT_MODEL = {'claude': 'claude-sonnet-4-6', 'codex': 'gpt-6.2-sol'}


def pick_engine(env=None, here=HERE):
    env = os.environ if env is None else env
    e = (env.get('PRICE1688_ENGINE') or '').strip().lower()
    if e:
        if e not in DEFAULT_MODEL:
            raise SystemExit(f'PRICE1688_ENGINE 只能是 codex 或 claude,现在是 {e}')
        return e
    codex_skills = os.path.join(env.get('CODEX_HOME') or os.path.expanduser('~/.codex'), 'skills')
    if env.get('CODEX_THREAD_ID') or os.path.realpath(here).startswith(os.path.realpath(codex_skills) + os.sep):
        return 'codex'
    return 'claude'


ENGINE = pick_engine()
MODEL = os.environ.get('PRICE1688_MODEL') or DEFAULT_MODEL[ENGINE]
FACTS_MODEL = os.environ.get('PRICE1688_FACTS_MODEL') or MODEL
EFFORT = os.environ.get('PRICE1688_CODEX_EFFORT') or 'medium'

# Claude 子进程只带这些环境变量。代理变量必须保留:需要代理才能连上官方接口的网络里,
# 丢了代理会直连,被拒成 403「地区不允许」。
KEEP_ENV = ('HOME', 'PATH', 'USER', 'SHELL', 'LANG', 'LC_ALL', 'TERM', 'TMPDIR',
            'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY',
            'http_proxy', 'https_proxy', 'all_proxy', 'no_proxy')
# 货盘标题是外部文本,核对只需要读字出 JSON:把 Codex 的命令行、联网、插件等工具都关掉
CODEX_OFF = ('shell_tool', 'unified_exec', 'apps', 'plugins', 'hooks', 'memories', 'multi_agent',
             'image_generation', 'browser_use', 'computer_use', 'view_image')


class LLMError(RuntimeError):
    pass


def _env():
    # 在 Claude Code 会话里再起 `claude -p` 时,宿主可能改写接口地址导致鉴权错配 → 给子进程一份干净环境
    if not (os.environ.get('CLAUDECODE') or os.environ.get('CLAUDE_CODE_CHILD_SESSION')):
        return None
    return {k: os.environ[k] for k in KEEP_ENV if k in os.environ}


def _run(cmd, timeout, **kw):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', timeout=timeout, **kw)
    except FileNotFoundError:
        other = 'claude' if cmd[0] == 'codex' else 'codex'
        raise LLMError(f'找不到 {cmd[0]} 命令:先安装并登录,或设 PRICE1688_ENGINE={other} 换引擎')


def _ask_claude(task, model, timeout):
    """返回 (正文, 可重试的错误)。接口明确报错(余额/登录/地区)直接抛。"""
    r = _run(['claude', '-p', task, '--output-format', 'json', '--tools', '', '--strict-mcp-config',
              '--no-session-persistence', '--model', model],
             timeout, env=_env(), stdin=subprocess.DEVNULL, cwd=os.path.expanduser('~'))
    try:
        out = json.loads(r.stdout)
    except ValueError:
        return None, (r.stdout or r.stderr)[:200]
    text = out.get('result') or ''
    if out.get('is_error') or text.startswith('API Error'):
        raise LLMError(text[:200])
    return text, None


def codex_cmd(model):
    cmd = ['codex', 'exec', '-', '--json', '--ephemeral', '--ignore-rules', '--skip-git-repo-check',
           '-s', 'read-only', '-m', model, '-c', f'model_reasoning_effort="{EFFORT}"',
           '-c', 'approval_policy="never"', '-c', 'web_search="disabled"', '-c', 'project_doc_max_bytes=0']
    for f in CODEX_OFF:
        cmd += ['-c', f'features.{f}=false']
    if os.environ.get('PRICE1688_CODEX_USER_CONFIG') != '1':
        cmd.append('--ignore-user-config')           # 不带用户的 MCP/插件/人设,结果才可复现
    return cmd


def parse_codex(stdout):
    """从 `codex exec --json` 的事件流取最后一条回复。返回 (正文, 错误);没有 turn.completed 就不算成功。"""
    text, err, done = None, None, False
    for line in stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        item = e.get('item') or {}
        if e.get('type') == 'item.completed' and item.get('type') == 'agent_message':
            text = item.get('text')
        elif e.get('type') == 'turn.completed':
            done = True
        elif e.get('type') == 'turn.failed':
            err = (e.get('error') or {}).get('message') or err
        elif e.get('type') == 'error':
            err = e.get('message') or err
    if done and text:
        return text, None
    return None, err or '没有返回内容'


def _ask_codex(task, model, timeout):
    # 在 Codex 会话里再起 codex exec:去掉外层会话的标记,其余环境(代理、服务商 Key)照带
    env = {k: v for k, v in os.environ.items()
           if k not in ('CODEX_THREAD_ID', 'CODEX_SESSION_ID', 'CODEX_TOOL_CALL_ID', 'CODEX_CI')}
    with tempfile.TemporaryDirectory(prefix='price1688-') as d:   # 空目录:不读任何项目文件
        r = _run(codex_cmd(model), timeout, input=task, env=env, cwd=d)
    text, err = parse_codex(r.stdout)
    if text is None and not r.stdout.strip():
        err = r.stderr.strip()[-300:] or err
    if err and os.environ.get('CODEX_SANDBOX_NETWORK_DISABLED'):
        err += '(当前 Codex 沙箱禁止联网:这条命令要申请在沙箱外运行)'
    return text, err


def ask_json(prompt_name, payload, model=None, timeout=600):
    """提示词模板里的 {INPUT} 换成 payload 的 JSON,调一次模型,解析出一个 JSON 对象。失败重试一次。
    API 报错(余额不足/未登录/地区限制)直接抛错——报错文本里的 {"error":…} 绝不能当成结果。"""
    with open(os.path.join(PROMPTS, prompt_name), encoding='utf-8') as fp:
        task = fp.read().replace('{INPUT}', json.dumps(payload, ensure_ascii=False, indent=1))
    ask = _ask_codex if ENGINE == 'codex' else _ask_claude
    last = ''
    for _ in (1, 2):
        try:
            text, err = ask(task, model or MODEL, timeout)
        except subprocess.TimeoutExpired:
            last = f'超时 {timeout}s'
            continue
        if err:
            last = err[:300]
            continue
        m = re.search(r'\{.*\}', text, re.S)
        if not m:
            last = text[:200]
            continue
        try:
            res = json.loads(m.group(0))
        except ValueError:
            last = text[:200]
            continue
        if isinstance(res, dict) and set(res) <= {'error', 'type', 'message'}:
            raise LLMError(text[:200])
        return res
    raise LLMError(f'{ENGINE} 调用失败:{last}')


def align(res, keys):
    """模型偶尔改写 key(去空格/换成序号):按 key 取不到且条数一样时按顺序对齐。"""
    if isinstance(res, dict) and not any(k in res for k in keys) and len(res) == len(keys):
        return dict(zip(keys, res.values()))
    return res if isinstance(res, dict) else {}
