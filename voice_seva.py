"""
VOICE SEVA - Offline Voice-Controlled Desktop Assistant
Hackathon prototype

Tested design: Python + Tkinter + Vosk + sounddevice + PyAutoGUI.
The speech-recognition model must be downloaded separately and placed in
the "model" folder (or selected in the app).

Important:
- Speech recognition runs locally with Vosk.
- Opening websites (for example, YouTube) requires internet.
- SOS only displays a confirmation/instructions; it does not place calls.
"""

import json
import os
import queue
import subprocess
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog, scrolledtext

try:
    import sounddevice as sd
    from vosk import Model, KaldiRecognizer
except ImportError:
    sd = None
    Model = None
    KaldiRecognizer = None

try:
    import pyautogui
except ImportError:
    pyautogui = None


APP_DIR = Path(__file__).resolve().parent
MODEL_DIR = APP_DIR / "model"
NOTES_DIR = APP_DIR / "notes"
NOTES_DIR.mkdir(exist_ok=True)

SAMPLE_RATE = 16000
AUDIO_QUEUE = queue.Queue()
STOP_EVENT = threading.Event()

# English commands plus Telugu transliterations.
# Telugu phrases work only if the chosen Vosk model can recognize Telugu.
COMMANDS = {
    "open notepad": "notepad",
    "open calculator": "calculator",
    "open browser": "browser",
    "open youtube": "youtube",
    "take a note": "note",
    "start note": "note",
    "sos": "sos",
    "help": "help",
    "stop listening": "stop",
    "notepad teruvu": "notepad",
    "calculator teruvu": "calculator",
    "browser teruvu": "browser",
    "youtube teruvu": "youtube",
    "note rayi": "note",
    "sahayam": "sos",
    "aapu": "stop",
}


class VoiceSevaApp:
    def __init__(self, root):
        self.root = root
        self.root.title("VOICE SEVA - Offline Voice Assistant")
        self.root.geometry("720x560")
        self.root.minsize(620, 480)

        self.model = None
        self.listening = False
        self.note_mode = False
        self.audio_thread = None

        self._build_ui()
        self.log("Welcome to VOICE SEVA.")
        self.log("Choose your Vosk model folder, then click Start Listening.")
        self.log("Try: open notepad, open calculator, take a note, help.")

    def _build_ui(self):
        title = tk.Label(
            self.root, text="VOICE SEVA",
            font=("Arial", 24, "bold"), fg="#173f7a"
        )
        title.pack(pady=(14, 2))

        subtitle = tk.Label(
            self.root,
            text="Control your computer using voice - offline speech recognition",
            font=("Arial", 10)
        )
        subtitle.pack(pady=(0, 12))

        model_frame = tk.Frame(self.root)
        model_frame.pack(fill="x", padx=18)

        self.model_label = tk.Label(
            model_frame, text=f"Model: {MODEL_DIR}",
            anchor="w", wraplength=520
        )
        self.model_label.pack(side="left", fill="x", expand=True)

        tk.Button(
            model_frame, text="Choose Model", command=self.choose_model
        ).pack(side="right")

        controls = tk.Frame(self.root)
        controls.pack(pady=12)

        self.start_button = tk.Button(
            controls, text="Start Listening", width=18,
            bg="#2d8a45", fg="white", command=self.start_listening
        )
        self.start_button.pack(side="left", padx=5)

        self.stop_button = tk.Button(
            controls, text="Stop", width=12,
            bg="#b84343", fg="white", command=self.stop_listening,
            state="disabled"
        )
        self.stop_button.pack(side="left", padx=5)

        self.status = tk.Label(
            self.root, text="Status: Not listening",
            font=("Arial", 10, "bold"), fg="#8a4b00"
        )
        self.status.pack(pady=3)

        tk.Label(
            self.root, text="Text fallback (if the room is noisy):",
            font=("Arial", 10, "bold")
        ).pack(anchor="w", padx=20, pady=(10, 2))

        fallback = tk.Frame(self.root)
        fallback.pack(fill="x", padx=18)

        self.text_entry = tk.Entry(fallback, font=("Arial", 11))
        self.text_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.text_entry.bind("<Return>", lambda event: self.run_text_command())

        tk.Button(
            fallback, text="Run", width=10, command=self.run_text_command
        ).pack(side="right")

        tk.Label(
            self.root, text="Activity",
            font=("Arial", 10, "bold")
        ).pack(anchor="w", padx=20, pady=(14, 2))

        self.output = scrolledtext.ScrolledText(
            self.root, height=14, wrap="word",
            font=("Consolas", 9), state="disabled"
        )
        self.output.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        footer = tk.Label(
            self.root,
            text="Privacy: voice is processed locally. Notes are saved on this computer.",
            font=("Arial", 8), fg="gray"
        )
        footer.pack(pady=(0, 8))

    def log(self, message):
        def write():
            self.output.configure(state="normal")
            self.output.insert("end", f"{datetime.now():%H:%M:%S}  {message}\n")
            self.output.see("end")
            self.output.configure(state="disabled")
        self.root.after(0, write)

    def choose_model(self):
        folder = filedialog.askdirectory(title="Select extracted Vosk model folder")
        if folder:
            self.load_model(Path(folder))

    def load_model(self, folder):
        if Model is None:
            messagebox.showerror(
                "Missing packages",
                "Install the required packages first:\n"
                "pip install -r requirements.txt"
            )
            return False
        try:
            self.log(f"Loading model from: {folder}")
            self.model = Model(str(folder))
            self.model_label.config(text=f"Model: {folder}")
            self.log("Vosk model loaded successfully.")
            return True
        except Exception as exc:
            messagebox.showerror("Model error", str(exc))
            self.log(f"Could not load model: {exc}")
            return False

    def start_listening(self):
        if sd is None or Model is None:
            messagebox.showerror(
                "Missing packages",
                "Open Command Prompt in the project folder and run:\n"
                "pip install -r requirements.txt"
            )
            return

        if self.model is None:
            if not MODEL_DIR.exists():
                messagebox.showwarning(
                    "Model required",
                    "Download and extract a Vosk speech model, then click "
                    "'Choose Model' and select its extracted folder."
                )
                return
            if not self.load_model(MODEL_DIR):
                return

        if self.listening:
            return

        self.listening = True
        STOP_EVENT.clear()
        self.start_button.config(state="disabled")
        self.stop_button.config(state="normal")
        self.status.config(text="Status: Listening...", fg="green")
        self.audio_thread = threading.Thread(target=self.listen_loop, daemon=True)
        self.audio_thread.start()
        self.log("Listening started. Speak a command.")

    def stop_listening(self):
        self.listening = False
        STOP_EVENT.set()
        self.start_button.config(state="normal")
        self.stop_button.config(state="disabled")
        self.status.config(text="Status: Not listening", fg="#8a4b00")
        self.log("Listening stopped.")

    def listen_loop(self):
        recognizer = KaldiRecognizer(self.model, SAMPLE_RATE)

        def audio_callback(indata, frames, time_info, status):
            if status:
                self.log(f"Audio status: {status}")
            AUDIO_QUEUE.put(bytes(indata))

        try:
            with sd.RawInputStream(
                samplerate=SAMPLE_RATE,
                blocksize=8000,
                dtype="int16",
                channels=1,
                callback=audio_callback
            ):
                while not STOP_EVENT.is_set():
                    try:
                        data = AUDIO_QUEUE.get(timeout=0.25)
                    except queue.Empty:
                        continue

                    if recognizer.AcceptWaveform(data):
                        result = json.loads(recognizer.Result())
                        phrase = result.get("text", "").strip()
                        if phrase:
                            self.root.after(0, lambda p=phrase: self.handle_recognized(p))
        except Exception as exc:
            self.log(f"Microphone error: {exc}")
            self.root.after(0, self.stop_listening)

    def normalize(self, phrase):
        return " ".join(phrase.lower().strip().replace(".", "").split())

    def handle_recognized(self, phrase):
        self.log(f"You said: {phrase}")
        if self.note_mode:
            self.save_note(phrase)
            self.note_mode = False
            self.log("Note mode finished.")
            return
        self.execute_command(phrase)

    def run_text_command(self):
        phrase = self.text_entry.get().strip()
        self.text_entry.delete(0, "end")
        if phrase:
            self.log(f"Text command: {phrase}")
            self.execute_command(phrase)

    def execute_command(self, phrase):
        normalized = self.normalize(phrase)

        # Accept simple variations such as "please open notepad".
        action = COMMANDS.get(normalized)
        if action is None:
            for key, value in COMMANDS.items():
                if key in normalized:
                    action = value
                    break

        if action == "notepad":
            self.open_notepad()
        elif action == "calculator":
            self.open_calculator()
        elif action == "browser":
            webbrowser.open("https://www.google.com")
            self.log("Opened browser (internet is needed for websites).")
        elif action == "youtube":
            webbrowser.open("https://www.youtube.com")
            self.log("Opened YouTube (internet is needed).")
        elif action == "note":
            self.note_mode = True
            self.log("Note mode: speak the note now. It will be saved locally.")
        elif action == "sos":
            self.show_sos()
        elif action == "help":
            self.show_help()
        elif action == "stop":
            self.stop_listening()
        else:
            self.log("Command not recognized. Try 'help' or use the text fallback.")

    def open_notepad(self):
        try:
            if os.name == "nt":
                subprocess.Popen(["notepad.exe"])
            else:
                subprocess.Popen(["gedit"])
            self.log("Opened text editor.")
        except Exception as exc:
            self.log(f"Could not open text editor: {exc}")

    def open_calculator(self):
        try:
            if os.name == "nt":
                subprocess.Popen(["calc.exe"])
            elif os.name == "darwin":
                subprocess.Popen(["open", "-a", "Calculator"])
            else:
                subprocess.Popen(["gnome-calculator"])
            self.log("Opened calculator.")
        except Exception as exc:
            self.log(f"Could not open calculator: {exc}")

    def save_note(self, text):
        filename = NOTES_DIR / f"note_{datetime.now():%Y%m%d_%H%M%S}.txt"
        try:
            filename.write_text(text + "\n", encoding="utf-8")
            self.log(f"Note saved: {filename.name}")
        except Exception as exc:
            self.log(f"Could not save note: {exc}")

    def show_sos(self):
        messagebox.showwarning(
            "VOICE SEVA - SOS",
            "SOS mode activated.\n\n"
            "This demo does not automatically call anyone.\n"
            "Please contact your trusted person or local emergency service."
        )
        self.log("SOS screen displayed. No call or message was sent.")

    def show_help(self):
        messagebox.showinfo(
            "VOICE SEVA commands",
            "Try these commands:\n\n"
            "• open notepad\n"
            "• open calculator\n"
            "• open browser\n"
            "• open youtube (internet required)\n"
            "• take a note, then speak your note\n"
            "• SOS\n"
            "• stop listening\n\n"
            "Telugu transliterations are included, but depend on the "
            "language support of the selected Vosk model."
        )
        self.log("Displayed command help.")


if __name__ == "__main__":
    root = tk.Tk()
    app = VoiceSevaApp(root)
    root.mainloop()
