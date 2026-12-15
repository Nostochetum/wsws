from http.server import HTTPServer, BaseHTTPRequestHandler
import os
import urllib.parse
import html as html_lib
import importlib
import json
from ws_engine import parse_and_run_whitespace

class WhitespaceHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed_path = urllib.parse.urlparse(self.path)
        path = parsed_path.path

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

        # 2. 石氏火星曆 (/mars)
        if path == "/mars":
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            try:
                import mars
                importlib.reload(mars)
                # 画面左上にトップページへ戻るリンクを差し込んで表示
                back_nav = '<div style="position:fixed;top:12px;left:16px;z-index:999;"><a href="/" style="color:#ffb830;text-decoration:none;font-size:0.9rem;">← トップページへ戻る</a></div>'
                page_html = mars.HTML_TEMPLATE.replace("<body>", f"<body>{back_nav}", 1)
                self.wfile.write(page_html.encode('utf-8'))
            except Exception as e:
                err = html_lib.escape(str(e))
                self.wfile.write(f"<h1>火星の暦 エラー</h1><pre>{err}</pre><p><a href='/'>戻る</a></p>".encode('utf-8'))
            return

        # mars.html をそのまま返す
        if path == "/mars.html":
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            if os.path.exists("mars.html"):
                with open("mars.html", "r", encoding="utf-8") as f:
                    self.wfile.write(f.read().encode('utf-8'))
            else:
                self.wfile.write(b"<h1>mars.html not found</h1>")
            return

        # mars_a.html をそのまま返す
        if path == "/mars_a.html":
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            if os.path.exists("mars_a.html"):
                with open("mars_a.html", "r", encoding="utf-8") as f:
                    self.wfile.write(f.read().encode('utf-8'))
            else:
                self.wfile.write(b"<h1>mars_a.html not found</h1>")
            return

        # mars_b.html をそのまま返す
        if path == "/mars_b.html":
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            if os.path.exists("mars_b.html"):
                with open("mars_b.html", "r", encoding="utf-8") as f:
                    self.wfile.write(f.read().encode('utf-8'))
            else:
                self.wfile.write(b"<h1>mars_b.html not found</h1>")
            return

        # 2-b. 石氏火星曆 リアルタイムJSON API (/api/now)
        if path == "/api/now":
            try:
                import mars
                data = json.dumps(mars.calculate_martian_calendar(), ensure_ascii=False).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except Exception as e:
                err = json.dumps({"error": str(e)}).encode('utf-8')
                self.send_response(500)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(err)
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

        # 5. リポジトリ直下に置かれた任意の .html ファイルを自動配信
        if path.endswith(".html"):
            filename = os.path.basename(urllib.parse.unquote(path))
            if filename.replace("_", "").replace("-", "").replace(".", "").isalnum() and os.path.isfile(filename):
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                with open(filename, "r", encoding="utf-8") as f:
                    self.wfile.write(f.read().encode('utf-8'))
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

    def log_message(self, format, *args):
        # 100msごとの /api/now アクセスでRenderのログが埋まるのを防ぐ
        if len(args) > 0 and "/api/now" in str(args[0]):
            return
        super().log_message(format, *args)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 10000))
    server = HTTPServer(('0.0.0.0', port), WhitespaceHandler)
    server.serve_forever()
