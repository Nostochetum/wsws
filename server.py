from http.server import HTTPServer, BaseHTTPRequestHandler
import os
import urllib.parse
import html as html_lib
import importlib
import io
import contextlib


def parse_and_run_whitespace(code, stdin_text=""):
    """Whitespace実行エンジン（標準入力・UTF-8対応）"""
    cleaned = [c for c in code if c in (' ', '\t', '\n')]

    tokens = []
    i = 0
    n = len(cleaned)
    while i < n:
        c = cleaned[i]
        if c == ' ':
            tokens.append('S')
            i += 1
        elif c == '\t':
            tokens.append('T')
            i += 1
        elif c == '\n':
            tokens.append('L')
            i += 1

    def read_number(idx):
        if idx >= len(tokens):
            return 0, idx
        sign = 1
        if tokens[idx] == 'T':
            sign = -1
            idx += 1
        elif tokens[idx] == 'S':
            sign = 1
            idx += 1
        val = 0
        while idx < len(tokens) and tokens[idx] != 'L':
            val <<= 1
            if tokens[idx] == 'T':
                val |= 1
            idx += 1
        if idx < len(tokens) and tokens[idx] == 'L':
            idx += 1
        return sign * val, idx

    def read_label(idx):
        bits = []
        while idx < len(tokens) and tokens[idx] != 'L':
            bits.append(tokens[idx])
            idx += 1
        if idx < len(tokens) and tokens[idx] == 'L':
            idx += 1
        return "".join(bits), idx

    labels = {}
    scan = 0
    while scan < len(tokens):
        imp = tokens[scan]
        scan += 1
        if imp == 'S':
            if scan >= len(tokens):
                break
            c2 = tokens[scan]
            scan += 1
            if c2 == 'S':
                _, scan = read_number(scan)
            elif c2 == 'L':
                c3 = tokens[scan] if scan < len(tokens) else ''
                scan += 1
                if c3 in ('S', 'T'):
                    _, scan = read_number(scan)
        elif imp == 'T':
            if scan + 1 >= len(tokens):
                break
            c2 = tokens[scan]
            c3 = tokens[scan + 1]
            scan += 2
            if c2 == 'S' and c3 in ('S', 'T', 'L'):
                pass
            elif c2 == 'T' and c3 in ('S', 'T'):
                pass
            elif c2 == 'L' and c3 in ('S', 'T'):
                pass
        elif imp == 'L':
            if scan + 1 >= len(tokens):
                break
            c2 = tokens[scan]
            c3 = tokens[scan + 1]
            scan += 2
            if c2 == 'S' and c3 == 'S':
                lbl, scan = read_label(scan)
                labels[lbl] = scan
            elif c2 == 'S' and c3 in ('T', 'L'):
                _, scan = read_label(scan)
            elif c2 == 'T' and c3 in ('S', 'T'):
                _, scan = read_label(scan)

    stack = []
    heap = {}
    call_stack = []
    output_bytes = bytearray()
    input_chars = list(stdin_text)
    idx = 0
    length = len(tokens)
    steps = 0
    max_steps = 2000000

    try:
        while idx < length:
            steps += 1
            if steps > max_steps:
                return "実行時エラー: ステップ上限に達しました"

            imp = tokens[idx]
            idx += 1

            if imp == 'S':
                if idx >= length:
                    break
                c2 = tokens[idx]
                idx += 1
                if c2 == 'S':
                    val, idx = read_number(idx)
                    stack.append(val)
                elif c2 == 'T':
                    if idx >= length:
                        break
                    c3 = tokens[idx]
                    idx += 1
                    if c3 == 'S':
                        n_idx, idx = read_number(idx)
                        target = len(stack) - 1 - n_idx
                        if 0 <= target < len(stack):
                            stack.append(stack[target])
                        else:
                            raise IndexError("スタック参照範囲外 (Copy nth)")
                    elif c3 == 'L':
                        n_idx, idx = read_number(idx)
                        if stack:
                            top = stack.pop()
                            remove_pos = len(stack) - n_idx
                            if 0 <= remove_pos <= len(stack):
                                for _ in range(min(n_idx, len(stack))):
                                    stack.pop()
                                stack.append(top)
                            else:
                                raise IndexError("スタック操作範囲外")
                        else:
                            raise IndexError("スタックが空です")
                elif c2 == 'L':
                    if idx >= length:
                        break
                    c3 = tokens[idx]
                    idx += 1
                    if c3 == 'S':
                        if stack:
                            stack.append(stack[-1])
                        else:
                            raise IndexError("スタックが空です (Duplicate)")
                    elif c3 == 'T':
                        if len(stack) >= 2:
                            stack[-1], stack[-2] = stack[-2], stack[-1]
                        else:
                            raise IndexError("スタック要素不足 (Swap)")
                    elif c3 == 'L':
                        if stack:
                            stack.pop()
                        else:
                            raise IndexError("スタックが空です (Discard)")

            elif imp == 'T':
                if idx + 1 >= length:
                    break
                c2 = tokens[idx]
                c3 = tokens[idx + 1]
                idx += 2

                if c2 == 'S':
                    if len(stack) < 2:
                        raise IndexError("演算に必要なスタック要素が不足しています")
                    b = stack.pop()
                    a = stack.pop()
                    if c3 == 'S':
                        stack.append(a + b)
                    elif c3 == 'T':
                        stack.append(a - b)
                    elif c3 == 'L':
                        stack.append(a * b)
                elif c2 == 'T':
                    if len(stack) < 2:
                        raise IndexError("除算に必要なスタック要素が不足しています")
                    b = stack.pop()
                    a = stack.pop()
                    if b == 0:
                        raise ZeroDivisionError("ゼロ除算エラー")
                    if c3 == 'S':
                        q = int(a / b) if (a * b < 0 and a % b != 0) else (a // b)
                        stack.append(q)
                    elif c3 == 'T':
                        r = a - int(a / b) * b if (a * b < 0 and a % b != 0) else (a % b)
                        stack.append(r)
                elif c2 == 'L':
                    if c3 == 'S':
                        if len(stack) < 2:
                            raise IndexError("ヒープ格納に必要な要素が不足しています")
                        val = stack.pop()
                        addr = stack.pop()
                        heap[addr] = val
                    elif c3 == 'T':
                        if not stack:
                            raise IndexError("ヒープ取得に必要なアドレスがありません")
                        addr = stack.pop()
                        stack.append(heap.get(addr, 0))
                    elif c3 == 'L':
                        # I/O 命令 (TL + L + ...)
                        if idx >= length:
                            break
                        io_cmd = tokens[idx]
                        idx += 1
                        if io_cmd == 'S':
                            if idx >= length:
                                break
                            ch_cmd = tokens[idx]
                            idx += 1
                            if ch_cmd == 'S':
                                if stack:
                                    char_code = stack.pop()
                                    output_bytes.append(char_code & 0xFF)
                            elif ch_cmd == 'T':
                                if stack:
                                    num_val = stack.pop()
                                    output_bytes.extend(str(num_val).encode('utf-8'))
                        elif io_cmd == 'T':
                            if idx >= length:
                                break
                            in_cmd = tokens[idx]
                            idx += 1
                            if in_cmd == 'S':
                                if not stack:
                                    raise IndexError("入力格納先アドレスがありません")
                                addr = stack.pop()
                                if input_chars:
                                    ch = input_chars.pop(0)
                                    heap[addr] = ord(ch)
                                else:
                                    heap[addr] = -1
                            elif in_cmd == 'T':
                                if not stack:
                                    raise IndexError("入力格納先アドレスがありません")
                                addr = stack.pop()
                                while input_chars and input_chars[0] in (' ', '\t', '\n', '\r'):
                                    input_chars.pop(0)
                                num_str = ""
                                if input_chars and input_chars[0] == '-':
                                    num_str += input_chars.pop(0)
                                while input_chars and input_chars[0] in '0123456789':
                                    num_str += input_chars.pop(0)
                                heap[addr] = int(num_str) if num_str and num_str != '-' else 0

            elif imp == 'L':
                if idx + 1 >= length:
                    break
                c2 = tokens[idx]
                c3 = tokens[idx + 1]
                idx += 2
                if c2 == 'S' and c3 == 'S':
                    _, idx = read_label(idx)
                elif c2 == 'S' and c3 == 'T':
                    lbl, _ = read_label(idx)
                    _, idx = read_label(idx)
                    call_stack.append(idx)
                    if lbl in labels:
                        idx = labels[lbl]
                    else:
                        raise KeyError(f"未定義のラベル (Call): {lbl}")
                elif c2 == 'S' and c3 == 'L':
                    lbl, _ = read_label(idx)
                    _, idx = read_label(idx)
                    if lbl in labels:
                        idx = labels[lbl]
                    else:
                        raise KeyError(f"未定義のラベル (Jump): {lbl}")
                elif c2 == 'T' and c3 == 'S':
                    lbl, _ = read_label(idx)
                    _, idx = read_label(idx)
                    if not stack:
                        raise IndexError("条件分岐に必要な値がスタックにありません")
                    if stack.pop() == 0:
                        if lbl in labels:
                            idx = labels[lbl]
                        else:
                            raise KeyError(f"未定義のラベル (Jz): {lbl}")
                elif c2 == 'T' and c3 == 'T':
                    lbl, _ = read_label(idx)
                    _, idx = read_label(idx)
                    if not stack:
                        raise IndexError("条件分岐に必要な値がスタックにありません")
                    if stack.pop() < 0:
                        if lbl in labels:
                            idx = labels[lbl]
                        else:
                            raise KeyError(f"未定義のラベル (Jn): {lbl}")
                elif c2 == 'T' and c3 == 'L':
                    if call_stack:
                        idx = call_stack.pop()
                    else:
                        raise IndexError("リターン先がありません")
                elif c2 == 'L' and c3 == 'L':
                    break

        res = output_bytes.decode('utf-8', errors='replace')
        return res if res else "（出力結果はありませんでした）"
    except Exception as e:
        return f"実行時エラー: {str(e)}"


def render_mars_page(query_params):
    """mars.py を読み込んで火星の暦ページHTMLを生成する"""
    if not os.path.exists("mars.py"):
        return """<!DOCTYPE html>
<html lang="ja">
<head><meta charset="utf-8"><title>火星の暦 - 未配置</title></head>
<body>
  <p><a href="/">← トップページへ戻る</a></p>
  <h1>🔴 火星の暦</h1>
  <p><code>mars.py</code> がまだ配置されていません。</p>
</body>
</html>"""

    try:
        import mars
        importlib.reload(mars)

        # 1. render_page(query_params) または render_html(query_params) があれば優先利用
        if hasattr(mars, "render_page") and callable(mars.render_page):
            out = mars.render_page(query_params)
            if isinstance(out, str) and "<html" in out.lower():
                return out
            body_html = str(out)
        elif hasattr(mars, "render_html") and callable(mars.render_html):
            out = mars.render_html(query_params)
            if isinstance(out, str) and "<html" in out.lower():
                return out
            body_html = str(out)
        else:
            # 2. 標準出力（printなど）をキャプチャして実行
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                if hasattr(mars, "main") and callable(mars.main):
                    try:
                        mars.main(query_params)
                    except TypeError:
                        mars.main()
                elif hasattr(mars, "run") and callable(mars.run):
                    try:
                        mars.run(query_params)
                    except TypeError:
                        mars.run()
            captured = buf.getvalue()
            body_html = f"<pre style='white-space: pre-wrap; font-family: monospace;'>{html_lib.escape(captured)}</pre>"

        return f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>火星の暦</title>
  <style>
    body {{ font-family: sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem; line-height: 1.6; }}
    nav {{ margin-bottom: 1.5rem; }}
  </style>
</head>
<body>
  <nav><a href="/">← トップページへ戻る</a></nav>
  <h1>🔴 火星の暦</h1>
  {body_html}
</body>
</html>"""

    except Exception as e:
        err_text = html_lib.escape(str(e))
        return f"""<!DOCTYPE html>
<html lang="ja">
<head><meta charset="utf-8"><title>火星の暦 - エラー</title></head>
<body>
  <p><a href="/">← トップページへ戻る</a></p>
  <h1>🔴 火星の暦（実行エラー）</h1>
  <pre>{err_text}</pre>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query_params = urllib.parse.parse_qs(parsed.query)

        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()

        # 1. トップページ (/)：各ページへのリンク集
        if path == "/":
            html = """<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Nostochetum Workspace</title>
  <style>
    body { font-family: sans-serif; max-width: 800px; margin: 2rem auto; padding: 0 1rem; line-height: 1.7; }
    ul { padding-left: 1.2rem; }
    li { margin-bottom: 0.75rem; }
    a { font-size: 1.1rem; }
  </style>
</head>
<body>
  <h1>Nostochetum Workspace</h1>
  <p>公開中のページ一覧です。</p>
  <ul>
    <li><a href="/mars">🔴 火星の暦（/mars）</a></li>
    <li><a href="/ws">🌌 Whitespace Web Server（/ws）</a></li>
    <li><a href="/ws/test">🧪 Whitespace 任意コードテスト（/ws/test）</a></li>
  </ul>
</body>
</html>"""
            self.wfile.write(html.encode('utf-8'))
            return

        # 2. 火星の暦 (/mars)
        if path == "/mars":
            html = render_mars_page(query_params)
            self.wfile.write(html.encode('utf-8'))
            return

        # 3. Whitespace 任意コードテスト (/ws/test)
        if path == "/ws/test":
            code_input = query_params.get("code", [""])[0]
            stdin_input = query_params.get("stdin", [""])[0]
            result_html = ""
            if "code" in query_params:
                res = parse_and_run_whitespace(code_input, stdin_input)
                result_html = f"""
                <div style="margin-top: 20px; padding: 15px; background: #1e1e1e; color: #d4d4d4; border-radius: 5px;">
                  <h3>🚀 実行結果</h3>
                  <pre style="white-space: pre-wrap; word-wrap: break-word;">{html_lib.escape(res)}</pre>
                </div>
                """

            escaped_code = html_lib.escape(code_input)
            escaped_stdin = html_lib.escape(stdin_input)
            html = f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <title>Whitespace 任意コードテスト</title>
</head>
<body style="font-family: sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem;">
  <p><a href="/">← トップページへ戻る</a> | <a href="/ws">🌌 Whitespace Web Server (/ws) へ</a></p>
  <h1>🧪 Whitespace 任意コードテスト</h1>
  <form method="GET" action="/ws/test">
    <h3>📝 Whitespace コード</h3>
    <textarea name="code" style="width: 100%; height: 180px; background: #2d2d2d; color: #4ec9b0; font-family: monospace; padding: 10px; border: 1px solid #444; border-radius: 5px;" placeholder="Whitespaceコードを入力...">{escaped_code}</textarea>
    <h3>📥 標準入力 (stdin)</h3>
    <textarea name="stdin" style="width: 100%; height: 70px; background: #2d2d2d; color: #ce9178; font-family: monospace; padding: 10px; border: 1px solid #444; border-radius: 5px;" placeholder="プログラムへ渡す入力値（数値や文字列など）">{escaped_stdin}</textarea><br><br>
    <button type="submit" style="padding: 10px 20px; background: #0e639c; color: white; border: none; border-radius: 5px; font-size: 1em; cursor: pointer;">🚀 実行する</button>
  </form>
  {result_html}
</body>
</html>"""
            self.wfile.write(html.encode('utf-8'))
            return

        # 4. 従来の Whitespace 実行ページ (/ws)
        if path == "/ws":
            ws_code = ""
            if os.path.exists("app.ws"):
                with open("app.ws", "r", encoding="utf-8", errors="ignore") as f:
                    ws_code = f.read()

            result = parse_and_run_whitespace(ws_code)
            sp_count = ws_code.count(' ')
            tb_count = ws_code.count('\t')
            nl_count = ws_code.count('\n')

            vis_code = (
                ws_code
                .replace(' ', '␣')
                .replace('\t', '→')
                .replace('\r\n', '↵\n')
                .replace('\n', '↵\n')
            )

            html = f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <title>Whitespace Web Server</title>
</head>
<body style="font-family: sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem;">
  <p><a href="/">← トップページへ戻る</a></p>
  <h2>🌌 wswsws, Whitespace Web server Workspace</h2>
  <h3>🚀 実行結果</h3>
  <pre style="background: #1e1e1e; color: #d4d4d4; padding: 15px; border-radius: 5px; white-space: pre-wrap;">{html_lib.escape(result)}</pre>
  <h3>📄 app.ws のソースコード</h3>
  <pre style="background: #f4f4f4; color: #222; padding: 15px; border-radius: 5px; white-space: pre-wrap; max-height: 360px; overflow-y: auto;">{html_lib.escape(vis_code)}</pre>
  <h3>📊 コード解析 (文字数統計)</h3>
  <p>スペースの数: <em>{sp_count}</em> 個 タブの数: <em>{tb_count}</em> 個 改行の数: <em>{nl_count}</em> 個</p>
  <p>🧪 任意コードの動作確認はこちら: <a href="/ws/test">コードテストページ (/ws/test) へ</a></p>
</body>
</html>"""
            self.wfile.write(html.encode('utf-8'))
            return

        # 存在しないパス
        self.send_response(404)
        html = """<!DOCTYPE html>
<html lang="ja">
<head><meta charset="utf-8"><title>404 Not Found</title></head>
<body style="font-family: sans-serif; max-width: 800px; margin: 2rem auto; padding: 0 1rem;">
  <h1>404 Not Found</h1>
  <p><a href="/">トップページへ戻る</a></p>
</body>
</html>"""
        self.wfile.write(html.encode('utf-8'))


def main():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"Serving on port {port}...")
    server.serve_forever()


if __name__ == "__main__":
    main()
