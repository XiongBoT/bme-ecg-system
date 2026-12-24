"""Per-user settings for the Windows workbench. Never accept credentials on argv."""
import ctypes
from ctypes import wintypes
import getpass
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import sys
import tempfile

from .insights import ENV, PRESET, PROVIDER_ERRORS, validate


def verify_key(config):
    """Check the preset account without generating a report or sending any ECG."""
    url,model,key=config
    if (url, model)!=PRESET:
        raise ValueError('仅可验证预设服务')
    client=HTTPSConnection('api.deepseek.com',timeout=15)
    try:
        client.request('GET','/models',headers={'Authorization':'Bearer '+key})
        reply=client.getresponse()
        if reply.status!=200:
            raise ValueError({401:'密钥无效',402:'余额不足',403:'服务拒绝访问',429:'请求过于频繁'}.get(
                reply.status,'服务返回错误'))
        result=json.loads(reply.read(65537))
        if not (isinstance(result,dict) and isinstance(result.get('data'),list) and
                any(isinstance(item,dict) and item.get('id')==model for item in result['data'])):
            raise ValueError('服务未提供预设模型')
    finally:
        client.close()


class Blob(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('data', ctypes.c_void_p)]


def protect(value, decrypt=False):
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    fn.argtypes = [ctypes.POINTER(Blob)] + [ctypes.c_void_p]*4 + [wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    buffer = ctypes.create_string_buffer(value)
    source = Blob(len(value), ctypes.addressof(buffer))
    output = Blob()
    # CRYPTPROTECT_UI_FORBIDDEN. Use the current Windows identity, never machine scope.
    if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(output.data))


def location():
    return Path(os.environ['LOCALAPPDATA']) / 'ECG-AI-1226' / 'config.bin'


def load():
    try:
        raw = location().read_bytes()
        if not raw or len(raw) > 32768:
            return None
        config = json.loads(protect(raw, decrypt=True))
        if isinstance(config, list) and len(config) == 3:
            return validate(*config)
    except (ValueError, OSError, KeyError, RecursionError):
        return None


def save(config):
    sealed = protect(json.dumps(validate(*config)).encode())
    path = location()
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(sealed)
            f.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def desktop_command(action, stream):
    """Private launcher pipe. Never expose credentials or setters over HTTP."""
    if os.name != 'nt' or not os.environ.get('LOCALAPPDATA'):
        return 'unsupported'
    if any(key in os.environ for key in ENV):
        return 'environment'
    if action == '--status-gui':
        return 'saved' if load() else 'local'
    if action == '--clear-gui':
        if stream.readline(32).strip() != 'CONFIRM':
            return 'cancelled'
        location().unlink(missing_ok=True)
        return 'cleared'
    if action != '--verify-gui':
        return 'cancelled'
    try:
        value = stream.readline(4100)
        if not value.endswith('\n'):
            return 'invalid'
        config = validate(*PRESET, value.strip())
        verify_key(config)
    except (ValueError, *PROVIDER_ERRORS):
        return 'invalid'
    save(config)
    return 'saved'


def main():
    if len(sys.argv)==2 and sys.argv[1] in ('--status-gui','--clear-gui','--verify-gui'):
        print(desktop_command(sys.argv[1],sys.stdin))
        return 0
    if os.name != 'nt' or not os.environ.get('LOCALAPPDATA'):
        print('请在 Windows 本机运行配置工具。')
        return 1
    if any(name in os.environ for name in ENV):
        print('已有 ECG_AI 环境变量，优先使用环境设置。请先移除这些变量再使用本机配置。')
        return 1
    if sys.argv[1:] == ['--status']:
        print('已配置' if load() else '未配置')
        return 0
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print('请在本机交互窗口输入。')
        return 1
    print('心电健康助手  ·  AI 解读设置\n服务地址和模型已预填。密钥仅保存在本机当前 Windows 用户下。')
    print('使用这台电脑工作台的账号均可在逐次确认后使用此额度。')
    print('直接回车设置 DeepSeek，输入 D 清除当前配置，输入 Q 退出。')
    action = input('请选择  ').strip().upper()
    if action == 'D':
        if input('确定删除本机 AI 配置？输入 YES 确认  ') == 'YES':
            location().unlink(missing_ok=True)
            print('已清除，工作台将使用本地解读。')
        return 0
    if action:
        return 0
    print(*PRESET)
    print('输入密钥并回车将查询 DeepSeek 可用模型，不发送心电数据或生成解读。')
    print('不读取个人报告。输入时不显示字符，留空退出。')
    while True:
        key = getpass.getpass('DeepSeek API Key  ').strip()
        if not key:
            return 0
        try:
            config = validate(*PRESET, key)
            verify_key(config)
        except PROVIDER_ERRORS as exc:
            reason = str(exc)
            if reason not in ('密钥无效', '余额不足', '服务拒绝访问', '请求过于频繁', '服务返回错误'):
                reason = '请检查网络、输入格式或模型响应'
            print('验证失败，未更改原配置。'+reason+'。可重新输入，或按回车退出。')
            continue
        save(config)
        print('DeepSeek 验证通过，已加密保存。请重新打开测量报告，展开“本地解读”。')
        return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (EOFError, KeyboardInterrupt):
        sys.exit(1)
    except OSError:
        print('本机配置读写失败，请检查 Windows 用户环境。')
        sys.exit(1)
