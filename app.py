from flask import Flask, request, jsonify, render_template_string
import os
from datetime import datetime

app = Flask(__name__)

HTML = """
<!DOCTYPE html>
<html>
<head>
<title>VOCIE SEVA</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font-family:Arial;text-align:center;background:#0f172a;color:white;padding:20px}
button{font-size:20px;padding:15px 30px;border-radius:50px;border:none;background:#22c55e;color:white;cursor:pointer}
#out{margin-top:20px;font-size:22px;background:#1e293b;padding:20px;border-radius:15px;min-height:80px}
</style>
</head>
<body>
<h1>VOCIE SEVA</h1>
<p>Button nokki matladu</p>
<button onclick="startListening()">Matladu</button>
<div id="out">Nenu vinnadaniki ready...</div>
<script>
function startListening(){
  const rec = new (window.SpeechRecognition || window.webkitSpeechRecognition)();
  rec.lang = 'te-IN';
  document.getElementById('out').innerText = 'Vinutunnanu...';
  rec.onresult = async (e) => {
    const text = e.results[0][0].transcript;
    document.getElementById('out').innerText = 'Nuvvu: ' + text;
    const res = await fetch('/command', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({text:text})});
    const data = await res.json();
    document.getElementById('out').innerText += '\\nSeva: ' + data.reply;
    const sp = new SpeechSynthesisUtterance(data.reply);
    sp.lang = 'te-IN';
    speechSynthesis.speak(sp);
    if(data.reply == "Opening YouTube"){
      window.open("https://www.youtube.com", "_blank");
    }
    if(data.reply == "Opening Google"){
      window.open("https://www.google.com", "_blank");
    }
  };
  rec.start();
}
</script>
</body>
</html>
"""

@app.route('/')
def home():
    return render_template_string(HTML)

@app.route('/command', methods=['POST'])
def command():
    text = request.json.get('text','').lower()
    if 'hello' in text or 'hi' in text or 'namaste' in text:
        reply = "Namaste! Nenu VOCIE SEVA ni, em kavali?"
    elif 'youtube' in text:
        reply = "Opening YouTube"
    elif 'google' in text:
        reply = "Opening Google"
    elif 'time' in text or 'samayam' in text:
        reply = "Ippudu time " + datetime.now().strftime("%I:%M %p")
    elif 'thank' in text or 'dhanyavad' in text:
        reply = "Meeku dhanyavadalu, inkemaina kavala?"
    else:
        reply = "Nenu vinnanu: " + text + ". Daniki nenu inka nerchukuntunnanu."
    return jsonify({"reply": reply})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)