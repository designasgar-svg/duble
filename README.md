
# Duble — Smart Subtitle Translator & Dubber

A lightweight, local web-based tool built with **Flask** and **SocketIO** that translates and dubs video subtitles in real time. Designed and tuned to run smoothly on **mobile environments (Android / Termux)** as well as desktop browsers.
[Watch / Download Demo (`demo.mp4`)](https://github.com/designasgar-svg/duble/blob/main/demo.mp4)

## 🎯 Why I Built This (Language Learning Workflow)

Designed as a practical language-learning companion: pick a movie or show you enjoy along with its subtitle file (or embedded text subtitles), watch the scene, and listen to the dubbed audio in your target language to build comprehension naturally.

## ✨ Key Features

- **Real-time Streaming Pipeline:** Processes subtitles in parallel batches (`ThreadPoolExecutor`) and streams audio chunks to the browser via WebSockets so playback can start after just 3 lines are ready.
- **Dynamic Audio Sync (`playbackRate`):** Automatically calculates and adjusts the dubbed audio speed (up to `1.75x`) so longer translated sentences fit within the original subtitle time window.
- **Manual Sync Controls:** Quick `+0.5s` / `-0.5s` offset adjustments available both in the main panel and inside fullscreen mode.
- **Mobile-First UX:** Includes a pseudo-landscape fullscreen fallback, touch-screen lock, double-tap to seek (`±5s`), and press-and-hold `2x` fast-forward.
- **Resilient State Management:** Features a non-refreshing **Reset** button (`/clear_dub_audio` + frontend state reset) and in-memory subtitle caching to recover quickly from network drops or server restarts.
- **Embedded Subtitle Detection:** Uses `ffprobe` / `ffmpeg` to automatically detect and extract text-based embedded subtitles (`.srt`, `.ass`, `.ssa`).

## 🛠️ Tech Stack

- **Backend:** Python, Flask, Flask-SocketIO (`threading` mode)
- **Subtitle & Media:** `pysubs2`, `pysrt`, `ffmpeg` / `ffprobe`
- **Translation & TTS:** `translatepy`, `edge-tts`
- **Frontend:** Vanilla JavaScript, HTML5 Video/Audio API, Socket.IO client

## 📋 Prerequisites

1. **Python 3.10+**
2. **`ffmpeg`** (includes `ffprobe`) installed on your system:
   - **Termux (Android):**
     ```bash
     pkg update && pkg install python ffmpeg
     ```
   - **Ubuntu / Debian:**
     ```bash
     sudo apt update && sudo apt install python3 python3-pip ffmpeg
     ```

## 🚀 Installation & Usage

1. **Clone the repository:**

   ```bash
   git clone https://github.com/designasgar-svg/duble.git
   cd duble
   ```
2. **Install Python dependencies:**

   ```bash
   pip install -r requirements.txt
   ```
3. **Run the server:**

   ```bash
   python Ms.py
   ```
4. **Open in your browser:**
   Navigate to `http://127.0.0.1:5000`, select a video file (and optionally an external `.srt`/`.ass` file), choose your subtitle and dubbing languages, and click **Start Processing**.

## ⚠️ Limitations & Notes

- **Subtitle Required (No Audio Transcription):** This tool does **not** transcribe speech from audio automatically (no ASR/Whisper pipeline). You must provide a subtitle source—either an external file (`.srt`, `.ass`, `.ssa`) or a video with an embedded text-based subtitle stream that `ffmpeg` can extract; otherwise processing will not run.
- **Third-Party API Reliance:** Translation (`translatepy`) and TTS (`edge-tts`) rely on external web services. Occasional rate-limiting or timeouts can happen; retry logic and reduced worker concurrency (`max_workers=3`) are included to keep Termux stable.
- **Local Temporary Storage:** Generated `.mp3` chunks are stored temporarily in `static/dub_audio/` and cleared automatically on new runs or via the **Reset** button.

## 📄 License

This project is open source and available for personal and educational use.
