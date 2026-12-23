"""Minimal local-only chat website, implemented using the Python standard library."""
import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from spedicus.inference import LocalChat

PAGE = r'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Spedicus AI · Local</title>
<style>body{font:16px system-ui;background:#0e1514;color:#e8efed;max-width:800px;margin:30px auto;padding:16px}
header{display:flex;align-items:center;gap:12px}h1{font-size:26px;margin:0}small{color:#9eaea7}
#messages{margin:24px 0;min-height:300px;max-height:56vh;overflow:auto}
.bubble{padding:12px 16px;white-space:pre-wrap;border-radius:14px;margin:12px 0;line-height:1.5}
.user{background:#1a3931;margin-left:16%}.assistant{background:#202927;margin-right:16%}
form{display:flex;gap:8px}textarea{flex:1;resize:vertical;min-height:50px;padding:12px;border:1px solid #52615b;border-radius:10px;background:#18211e;color:#fff;font:inherit}
button{padding:0 20px;border:0;border-radius:10px;background:#8acdad;color:#092017;font-weight:700;cursor:pointer}
button:disabled{opacity:.5}footer{margin-top:14px;color:#879c91;font-size:13px}</style></head>
<body><header><div><h1>Spedicus AI</h1><small>Offline · From-scratch neural network · Localhost only</small></div></header>
<div id="messages" aria-live="polite"></div><form id="form"><textarea id="prompt" placeholder="Ask Spedicus AI..." required></textarea><button id="send">Send</button></form>
<footer>Experimental model: response quality depends on training. No third-party API calls.</footer>
<script>
const hist=[],msgs=document.querySelector('#messages'),form=document.querySelector('#form'),btn=document.querySelector('#send'),area=document.querySelector('#prompt');
function bubble(role,text){const el=document.createElement('div');el.className='bubble '+role;el.textContent=(role==='user'?'You: ':'Spedicus: ')+text;msgs.append(el);msgs.scrollTop=msgs.scrollHeight;return el;}
form.addEventListener('submit',async e=>{e.preventDefault();if(btn.disabled)return;const text=area.value.trim();if(!text)return;
area.value='';bubble('user',text);btn.disabled=true;const pending=bubble('assistant','Generating...');
try {const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:text,history:hist})});
const j=await r.json();if(!r.ok)throw new Error(j.error||'Generation failed');pending.textContent='Spedicus: '+j.reply;hist.push([text,j.reply]);}
catch(err){pending.textContent='Error: '+err.message;}finally{btn.disabled=false;area.focus();}});
</script></body></html>'''


def make_handler(chat):
    class Handler(BaseHTTPRequestHandler):
        def _json(self, payload, status=200):
            raw = json.dumps(payload).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path != '/':
                return self._json({'error': 'not found'}, 404)
            body = PAGE.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path != '/api/chat':
                return self._json({'error': 'not found'}, 404)
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 65536:
                    return self._json({'error': 'invalid request size'}, 400)
                data = json.loads(self.rfile.read(size))
                message = data['message']
                history = data.get('history', [])
                if not isinstance(message, str) or not isinstance(history, list):
                    return self._json({'error': 'invalid request'}, 400)
                reply = chat.reply(message[:4000], history[-4:])
                return self._json({'reply': reply})
            except Exception as exc:
                return self._json({'error': str(exc)}, 400)
    return Handler


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--model', default='checkpoints/arbor-chat.pt')
    p.add_argument('--abliteration', default=None)
    p.add_argument('--strength', type=float, default=1.0)
    p.add_argument('--device', choices=['auto', 'cpu', 'cuda'], default='auto')
    p.add_argument('--port', type=int, default=7860)
    args = p.parse_args()
    chat = LocalChat(args.model, args.device, args.abliteration, args.strength)
    server = HTTPServer(('127.0.0.1', args.port), make_handler(chat))
    print(f'Open http://127.0.0.1:{args.port} in your browser (Ctrl+C to quit).', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
