"""Loopback-only report inbox. Exposes HTML views and report IDs only."""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width">
<title>Research Inbox</title>
<style>body{font:17px/1.65 system-ui;max-width:680px;margin:10vh auto;padding:0 6%}
a{display:block;text-decoration:none;color:#254ebe;padding:14px 0;border-bottom:1px solid #ddd}
h1{font-size:44px;letter-spacing:-2px;margin:8px 0}small{color:#707580}
button{border:0;border-radius:24px;background:#1263de;color:white;padding:12px 18px}</style>
<small>AI INFRASTRUCTURE RESEARCH</small><h1>Research Inbox</h1>
<button id=notify>开启通知 · Enable notifications</button><main></main>
<script>
const button=document.getElementById('notify');
button.onclick=async()=>{button.textContent=window.Notification?await Notification.requestPermission():'Unsupported'};
let seen;
async function poll(){
 const rows=await (await fetch('/index')).json();
 const list=document.querySelector('main');
 list.textContent=rows.length?'':'暂无报告 · No reports yet';
 for(const [id,alert] of rows){
   const link=document.createElement('a');link.href='/'+id;link.textContent=id;list.append(link);
   if(seen && !seen.has(id) && alert && window.Notification && Notification.permission==='granted'){
     const n=new Notification('AI Infrastructure Research',{body:id,tag:id});
     n.onclick=()=>window.open(link.href);
   }
 }
 seen=new Set(rows.map(r=>r[0]));
}
poll();setInterval(poll,30000);
</script>"""


def server(base, port=8765):
    class Inbox(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") not in (f"127.0.0.1:{self.server.server_port}",
                                                f"localhost:{self.server.server_port}"):
                return self.send_error(403)
            mime = "text/html"
            if self.path == "/":
                data = PAGE
            elif self.path == "/index":
                data = json.dumps([(p.parent.name, json.loads(p.read_text())["notify"])
                                   for p in sorted(base.glob("????-??-??-*/brief.json"), reverse=True)])
                mime = "application/json"
            elif re.fullmatch(r"/\d{4}-\d\d-\d\d-(daily|weekly|quarterly)", self.path):
                path = base / self.path[1:] / "brief.html"
                if not path.is_file():
                    return self.send_error(404)
                data = path.read_text()
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(data.encode())

    return ThreadingHTTPServer(("127.0.0.1", port), Inbox)


def serve(base):
    with server(base) as http:
        print("http://127.0.0.1:8765", flush=True)
        http.serve_forever()
