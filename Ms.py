import asyncio
import os
import sys
import signal
import time
import traceback
import threading
import webbrowser
import subprocess
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
import pysubs2

# 1. Fix sys.argv issue in Termux before importing webview
if not sys.argv or sys.argv[0] is None:
    sys.argv = [""]

try:
    import webview
    HAS_WEBVIEW = True
except Exception:
    HAS_WEBVIEW = False

import edge_tts
from flask import Flask, render_template, request, send_from_directory, jsonify
from flask_socketio import SocketIO
import pysrt
from translatepy import Translator

def signal_handler(sig, frame):
    print("\n[!] Stopping application...")
    os._exit(0)

signal.signal(signal.SIGINT, signal_handler)

app = Flask(__name__)
app.config["SECRET_KEY"] = "independent_sub_audio_secret"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_AUDIO_DIR = os.path.join(BASE_DIR, "static", "dub_audio")
os.makedirs(STATIC_AUDIO_DIR, exist_ok=True)

@app.route('/clear_dub_audio', methods=['POST'])
def clear_dub_audio():
    """Remove temporary dubbed MP3 files."""
    for f in os.listdir(STATIC_AUDIO_DIR):
        try:
            os.remove(os.path.join(STATIC_AUDIO_DIR, f))
        except Exception:
            pass
    return jsonify({"status": "ok"})

@app.route('/check_video_sub', methods=['POST'])
def check_video_sub():
    """Inspect a video file for embedded subtitle streams."""
    if 'videoFile' not in request.files:
        return jsonify({"has_sub": False, "message": "No video file received."})
    
    file = request.files['videoFile']
    if file.filename == '':
        return jsonify({"has_sub": False, "message": "No file selected."})

    try:
        temp_dir = tempfile.gettempdir()
        temp_video_path = os.path.join(temp_dir, file.filename)
        file.save(temp_video_path)

        cmd = [
            "ffprobe", 
            "-v", "quiet", 
            "-print_format", "json", 
            "-show_streams", 
            temp_video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
        
        subtitle_streams = [s for s in data.get("streams", []) if s.get("codec_type") == "subtitle"]
        
        has_sub = len(subtitle_streams) > 0
        lang = "unknown"
        if has_sub:
            tags = subtitle_streams[0].get("tags", {})
            lang = tags.get("language", "default")

        try:
            os.remove(temp_video_path)
        except Exception:
            pass

        if has_sub:
            return jsonify({
                "has_sub": True, 
                "message": f"✅ Video contains embedded subtitles (language: {lang})."
            })
        else:
            return jsonify({
                "has_sub": False, 
                "message": "ℹ️ No embedded subtitles found. Please select an external SRT/ASS file."
            })

    except Exception as e:
        print(f"[!] Video subtitle check error: {e}")
        return jsonify({"has_sub": False, "message": "Failed to inspect video file (ffprobe may be missing)."}), 500

VOICE_MAPPING = {
    "ro": {"female": "ro-RO-AlinaNeural", "male": "ro-RO-EmilNeural"},
    "fa": {"female": "fa-IR-DilaraNeural", "male": "fa-IR-FaridNeural"},
    "en": {"female": "en-US-JennyNeural", "male": "en-US-GuyNeural"},
    "de": {"female": "de-DE-KatjaNeural", "male": "de-DE-KillianNeural"},
    "fr": {"female": "fr-FR-DeniseNeural", "male": "fr-FR-HenriNeural"},
    "es": {"female": "es-ES-ElviraNeural", "male": "es-ES-AlvaroNeural"},
    "it": {"female": "it-IT-ElsaNeural", "male": "it-IT-DiegoNeural"},
    "tr": {"female": "tr-TR-EmelNeural", "male": "tr-TR-AhmetNeural"},
    "ru": {"female": "ru-RU-SvetlanaNeural", "male": "ru-RU-DmitryNeural"},
    "ar": {"female": "ar-SA-ZariyahNeural", "male": "ar-SA-HamedNeural"},
    "zh": {"female": "zh-CN-XiaoxiaoNeural", "male": "zh-CN-YunjianNeural"}
}

translator = Translator()

def safe_single_translate(text, target_lang):
    """Safe translation wrapper with translatepy."""
    if not target_lang or target_lang == "none" or not text or not str(text).strip():
        return str(text) if text else ""
    try:
        res = translator.translate(text, destination_language=target_lang)
        if res and str(res).strip():
            return str(res).strip()
    except Exception as e:
        print(f"[!] Translation error: {e}")
    return str(text).strip()

def process_single_sub(sub_info, gender, audio_lang):
    if sys.is_finalizing():
        return None

    i, display_text, audio_text, start_ms, end_ms = sub_info
    audio_url = None

    clean_audio_text = str(audio_text).strip() if audio_text is not None else ""
    clean_display_text = str(display_text).strip() if display_text is not None else ""

    if not clean_audio_text:
        clean_audio_text = clean_display_text

    if audio_lang and audio_lang != "none" and clean_audio_text:
        voices = VOICE_MAPPING.get(audio_lang, VOICE_MAPPING["en"])
        voice = voices["female"] if gender == "female" else voices["male"]

        audio_filename = f"audio_{start_ms}_{i}.mp3"
        audio_out_path = os.path.join(STATIC_AUDIO_DIR, audio_filename)

        async def make_tts():
            communicate = edge_tts.Communicate(clean_audio_text, voice)
            await communicate.save(audio_out_path)

        max_retries = 2
        for attempt in range(max_retries + 1):
            try:
                if sys.is_finalizing():
                    break
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    loop.run_until_complete(make_tts())
                finally:
                    loop.close()

                if os.path.exists(audio_out_path) and os.path.getsize(audio_out_path) > 0:
                    audio_url = f"/static/dub_audio/{audio_filename}"
                    break
                raise RuntimeError("Empty audio file generated")
            except Exception as e:
                if attempt < max_retries:
                    time.sleep(0.6 * (attempt + 1))
                else:
                    print(f"[!] TTS error on line {i+1}: {e}")

    item = {
        "id": i,
        "display_text": clean_display_text,
        "start_ms": start_ms,
        "end_ms": end_ms,
        "audio_url": audio_url,
        "played": False
    }

    try:
        socketio.emit('chunk_ready', item)
    except Exception as e:
        print(f"[!] Socket emit error: {e}")

    return item

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/static/dub_audio/<filename>')
def serve_audio(filename):
    return send_from_directory(STATIC_AUDIO_DIR, filename)

@app.route('/process', methods=['POST'])
def process_srt():
    try:
        data = request.form
        srt_data = data.get('srt_data')
        gender = data.get('gender', 'male')
        text_lang = data.get('text_lang', 'fa')
        audio_lang = data.get('audio_lang', 'ro')
        start_from_ms = int(data.get('start_from_ms', 0) or 0)
        cutoff_ms = max(0, start_from_ms - 1000)

        video_file = request.files.get('video_file_obj')

        if not srt_data and video_file and video_file.filename != '':
            try:
                temp_dir = tempfile.gettempdir()
                temp_vid_path = os.path.join(temp_dir, f"extract_{video_file.filename}")
                video_file.save(temp_vid_path)

                temp_srt_path = os.path.join(temp_dir, "extracted_sub.srt")
                extract_cmd = [
                    "ffmpeg", "-y",
                    "-i", temp_vid_path,
                    "-map", "0:s:0",
                    temp_srt_path
                ]
                res = subprocess.run(extract_cmd, capture_output=True, text=True, timeout=15)
                if res.returncode == 0 and os.path.exists(temp_srt_path) and os.path.getsize(temp_srt_path) > 0:
                    with open(temp_srt_path, 'r', encoding='utf-8', errors='ignore') as f_srt:
                        srt_data = f_srt.read()

                for p in [temp_vid_path, temp_srt_path]:
                    if os.path.exists(p):
                        try:
                            os.remove(p)
                        except Exception:
                            pass
            except Exception as e:
                print(f"[!] Auto subtitle extraction error: {e}")

        if not srt_data:
            return jsonify({"status": "error", "message": "No subtitle found. Please upload an SRT file or select a video with embedded subtitles."}), 400

        def run_background_process():
            start_from_ms = int(data.get('start_from_ms', 0) or 0)
            cutoff_ms = max(0, start_from_ms - 1000)
            try:
                for f in os.listdir(STATIC_AUDIO_DIR):
                    try:
                        os.remove(os.path.join(STATIC_AUDIO_DIR, f))
                    except Exception:
                        pass

                try:
                    is_ass = "[Script Info]" in srt_data or "Dialogue:" in srt_data or "Events" in srt_data
                    suffix = ".ass" if is_ass else ".srt"
                    
                    temp_sub_fd, temp_sub_path = tempfile.mkstemp(suffix=suffix)
                    os.close(temp_sub_fd)
                    
                    with open(temp_sub_path, 'w', encoding='utf-8', errors='ignore') as f_sub:
                        f_sub.write(srt_data)
                        
                    subs = pysubs2.load(temp_sub_path)
                    
                    try:
                        os.remove(temp_sub_path)
                    except Exception:
                        pass
                        
                except Exception as err:
                    print(f"[!] Subtitle parsing error (pysubs2): {err}")
                    socketio.emit('status_update', {'msg': '❌ Invalid or unsupported subtitle format.'})
                    return

                raw_sub_data = []
                import re
                for i, sub in enumerate(subs):
                    text = sub.text
                    text = re.sub(r'\{[^}]*\}', '', text)
                    text = text.replace('\\N', ' ').replace('\\n', ' ').strip()
                    
                    if not text:
                        continue
                    
                    start_ms = int(sub.start)
                    end_ms = int(sub.end)
                    if end_ms < cutoff_ms:
                        continue
                    raw_sub_data.append((i, text, start_ms, end_ms))

                total_subs = len(raw_sub_data)
                if total_subs == 0:
                    socketio.emit('status_update', {'msg': '❌ No text content found in subtitle.'})
                    return

                batch_size = 10
                
                for b_start in range(0, total_subs, batch_size):
                    batch_items = raw_sub_data[b_start:b_start + batch_size]
                    progress = min(100, int(((b_start + len(batch_items)) / total_subs) * 100))
                    socketio.emit('status_update', {'msg': f'Processing batch ({progress}%)...'})

                    def process_single_item(item):
                        i, orig_text, start_ms, end_ms = item
                        d_text = safe_single_translate(orig_text, text_lang)
                        a_text = d_text if audio_lang == text_lang else safe_single_translate(orig_text, audio_lang)

                        sub_info = (i, d_text, a_text, start_ms, end_ms)
                        process_single_sub(sub_info, gender, audio_lang)

                    with ThreadPoolExecutor(max_workers=3) as executor:
                        executor.map(process_single_item, batch_items)

                socketio.emit('processing_finished', {})
                print("[✔] Parallel batch processing completed.")

            except Exception as bg_err:
                traceback.print_exc()

        t = threading.Thread(target=run_background_process, daemon=True)
        t.start()
        return jsonify({"status": "ok"})

    except Exception as e:
        print(f"[!] /process route error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == '__main__':
    url = 'http://127.0.0.1:5000'
    print(f"\n[+] Server started. Opening app at: {url}\n")

    use_native_gui = False
    if HAS_WEBVIEW:
        try:
            webview.create_window(
                title='Smart Subtitle Translator & Dubber',
                url=url,
                width=1000,
                height=800,
                resizable=True
            )
            use_native_gui = True
        except Exception:
            use_native_gui = False

    if use_native_gui:
        server_thread = threading.Thread(
            target=lambda: socketio.run(app, host='127.0.0.1', port=5000, debug=False, use_reloader=False),
            daemon=True
        )
        server_thread.start()
        webview.start()
    else:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
        socketio.run(app, host='127.0.0.1', port=5000, debug=False, use_reloader=False)