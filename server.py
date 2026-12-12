from http.server import HTTPServer, BaseHTTPRequestHandler
import os
import urllib.parse
import html as html_lib
import importlib
import io
import contextlib

from ws_engine import parse_and_run_whitespace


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


class WhitespaceHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed_path = urllib.parse.urlparse(self.path)
        path = parsed_path.path
        query_params = urllib.parse.parse_qs(parsed_path.query)

        # 1. トップページ (/)：index.html を読み込んで返す
        if path == "/":
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            if os.path.exists("index.html"):
                with open("index.html", "r", encoding="utf-8") as f:
                    self.wfile.write(f.read().encode('utf-8'))
            else:
                self.wfile.write(b"<h1>index.html not found</h1>")
            return

        # 2. 火星の暦 (/mars)
        if path == "/mars":
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            html = render_mars_page(query_params)
            self.wfile.write(html.encode('utf-8'))
            return

        # 3. Whitespace テストページ (/ws/test)
        if path == "/ws/test":
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            html = """<!DOCTYPE html>
<html>
    <head>
        <meta charset="utf-8">
        <title>Whitespace Code Test</title>
    </head>
    <body style="font-family: sans-serif; padding: 30px; background: #1e1e1e; color: #d4d4d4;">
        <h2>🧪 Whitespace コードテスト</h2>
        <form action="/ws/test" method="POST">
            <h3>📄 ソースコード</h3>
            <textarea name="code" style="width: 100%; height: 180px; background: #2d2d2d; color: #4ec9b0; font-family: monospace; padding: 10px; border: 1px solid #444; border-radius: 5px;" placeholder="Whitespaceコードを入力..."></textarea>
            
            <h3>📥 標準入力 (stdin)</h3>
            <textarea name="stdin" style="width: 100%; height: 70px; background: #2d2d2d; color: #ce9178; font-family: monospace; padding: 10px; border: 1px solid #444; border-radius: 5px;" placeholder="プログラムへ渡す入力値（数値や文字列など）"></textarea><br><br>
            
            <button type="submit" style="padding: 10px 20px; background: #0e639c; color: white; border: none; border-radius: 5px; font-size: 1em; cursor: pointer;">🚀 実行する</button>
        </form>
        <hr style="border: 0; border-top: 1px solid #444; margin-top: 30px;">
        <p><a href="/ws" style="color: #4ec9b0;">🌌 Whitespace Web Server (/ws) へ</a> | <a href="/" style="color: #4ec9b0;">🏠 トップページに戻る</a></p>
    </body>
</html>"""
            self.wfile.write(html.encode('utf-8'))
            return

        # 4. 従来の Whitespace 実行ページ (/ws)
        if path == "/ws":
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            ws_code = ""
            if os.path.exists("app.ws"):
                with open("app.ws", "r", encoding="utf-8", errors="ignore") as f:
                    ws_code = f.read()
                    
            visual_code = ws_code.replace(" ", "␣").replace("\t", "→\t").replace("\n", "↵\n")
            execution_result = parse_and_run_whitespace(ws_code)
            space_count = ws_code.count(' ')
            tab_count = ws_code.count('\t')
            line_count = ws_code.count('\n')

            html = f"""<!DOCTYPE html>
<html>
    <head>
        <meta charset="utf-8">
        <title>Whitespace Web Server</title>
    </head>
    <body style="font-family: sans-serif; padding: 30px; background: #1e1e1e; color: #d4d4d4;">
        <p><a href="/" style="color: #4ec9b0;">🏠 トップページに戻る</a></p>
        <h2>🌌 wswsws, Whitespace Web server Workspace</h2>
        
        <h3>🚀 実行結果</h3>
        <pre style="background: #2d2d2d; padding: 20px; border-radius: 8px; color: #ce9178; white-space: pre-wrap; font-family: monospace; font-size: 1.4em; border: 1px solid #444;">{execution_result}</pre>
        
        <h3>📄 app.ws のソースコード</h3>
        <pre style="background: #2d2d2d; padding: 15px; border-radius: 5px; color: #4ec9b0; overflow-x: auto; font-family: monospace;">{visual_code}</pre>
        
        <h3>📊 コード解析 (文字数統計)</h3>
        <div style="background: #2d2d2d; padding: 15px; border-radius: 5px; color: #9cdcfe; font-family: monospace;">
            スペースの数: <strong>{space_count}</strong> 個<br>
            タブの数: <strong>{tab_count}</strong> 個<br>
            改行の数: <strong>{line_count}</strong> 個
        </div>

        <hr style="border: 0; border-top: 1px solid #444; margin-top: 30px;">
        <p>🧪 任意コードの動作確認はこちら: <a href="/ws/test" style="color: #4ec9b0; text-decoration: underline;">コードテストページ (/ws/test) へ</a></p>
    </body>
</html>"""
            self.wfile.write(html.encode('utf-8'))
            return

        # 404
        self.send_response(404)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(b"<h1>404 Not Found</h1><p><a href='/'>Top</a></p>")

    def do_POST(self):
        parsed_path = urllib.parse.urlparse(self.path)
        if parsed_path.path != "/ws/test":
            self.send_response(404)
            self.end_headers()
            return

        content_length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(content_length).decode('utf-8', errors='ignore')
        
        params = urllib.parse.parse_qs(post_data)
        input_code = params.get('code', [''])[0]
        stdin_text = params.get('stdin', [''])[0]
        
        execution_result = parse_and_run_whitespace(input_code, stdin_text)
        visual_code = input_code.replace(" ", "␣").replace("\t", "→\t").replace("\n", "↵\n")

        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()

        html = f"""<!DOCTYPE html>
<html>
    <head>
        <meta charset="utf-8">
        <title>Whitespace Code Test Result</title>
    </head>
    <body style="font-family: sans-serif; padding: 30px; background: #1e1e1e; color: #d4d4d4;">
        <h2>🧪 Whitespace コードテスト結果</h2>
        
        <h3>🚀 実行結果</h3>
        <pre style="background: #2d2d2d; padding: 20px; border-radius: 8px; color: #ce9178; white-space: pre-wrap; font-family: monospace; font-size: 1.4em; border: 1px solid #444;">{execution_result}</pre>

        <h3>📥 与えた標準入力</h3>
        <pre style="background: #2d2d2d; padding: 10px; border-radius: 5px; color: #9cdcfe; font-family: monospace;">{stdin_text if stdin_text else "（入力なし）"}</pre>

        <h3>📄 ソースコード</h3>
        <pre style="background: #2d2d2d; padding: 15px; border-radius: 5px; color: #4ec9b0; overflow-x: auto; font-family: monospace;">{visual_code}</pre>

        <hr style="border: 0; border-top: 1px solid #444; margin-top: 30px;">
        <p><a href="/ws/test" style="color: #4ec9b0;">← 別のコードをテストする</a> | <a href="/ws" style="color: #4ec9b0;">🌌 Whitespace Web Server (/ws) へ</a> | <a href="/" style="color: #4ec9b0;">🏠 トップページに戻る</a></p>
    </body>
</html>"""
        self.wfile.write(html.encode('utf-8'))


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 10000))
    server = HTTPServer(('0.0.0.0', port), WhitespaceHandler)
    server.serve_forever()
