"""DataCode Co-Pilot: a small always-on-top lion for Windows."""

from __future__ import annotations

import argparse
import math
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, scrolledtext

from sql_checks import analyze_sql_file, format_findings


APP_TITLE = "DataCode Co-Pilot"
CODEX_TIMEOUT_SECONDS = 180


class DataCodeCopilot:
    def __init__(self, keep_screenshot: bool = False) -> None:
        self.root = tk.Tk()
        self.root.title(APP_TITLE)
        self.root.geometry("360x270+80+100")
        self.root.minsize(330, 270)
        self.root.configure(bg="#fff8ec")
        self.root.attributes("-topmost", True)
        self.root.resizable(False, False)

        self.events: queue.Queue[tuple[str, str]] = queue.Queue()
        self.history: list[tuple[str, str]] = []
        self.busy = False
        self.thinking_frame = 0
        self.blink_until = 0.0
        self.drag_origin: tuple[int, int] | None = None
        self.drag_moved = False
        self.keep_screenshot = keep_screenshot
        self.thinking_started: float | None = None
        self.elapsed_after_id: str | None = None
        self.sql_path: str | None = None
        self.csv_folder: str | None = None

        self._build_ui()
        self._animate()
        self.root.after(100, self._poll_events)

    def _build_ui(self) -> None:
        self.header = tk.Frame(self.root, bg="#fff8ec", height=36)
        self.header.pack(fill="x", padx=12, pady=(8, 0))
        tk.Label(self.header, text="DataCode Co-Pilot", bg="#fff8ec", fg="#51321f",
                 font=("Segoe UI", 12, "bold")).pack(side="left")
        tk.Button(self.header, text="×", command=self.root.destroy, relief="flat",
                  bg="#fff8ec", fg="#8a6048", activebackground="#ffe8cc",
                  font=("Segoe UI", 14), bd=0).pack(side="right")

        self.lion_canvas = tk.Canvas(self.root, width=330, height=215, bg="#fff8ec",
                                     highlightthickness=0, cursor="hand2")
        self.lion_canvas.pack(padx=15, pady=(0, 2))
        for widget in (self.lion_canvas, self.header):
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._drag)
            widget.bind("<ButtonRelease-1>", self._finish_drag)

        self.status = tk.Label(self.root, text="Click the lion to ask a question",
                               bg="#fff8ec", fg="#805d48", font=("Segoe UI", 9),
                               wraplength=330)
        self.status.pack(fill="x", padx=10)

        self.chat = tk.Frame(self.root, bg="#fff8ec")
        self.transcript = scrolledtext.ScrolledText(
            self.chat, height=9, wrap="word", state="disabled", relief="solid",
            bd=1, bg="#fffdf8", fg="#36271f", font=("Segoe UI", 9), padx=7, pady=5)
        self.transcript.pack(fill="both", expand=True)

        row = tk.Frame(self.chat, bg="#fff8ec")
        row.pack(fill="x", pady=(7, 0))
        self.question = tk.Entry(row, relief="solid", bd=1, font=("Segoe UI", 10))
        self.question.pack(side="left", fill="x", expand=True, ipady=6)
        self.question.bind("<Return>", lambda _event: self.ask(False))
        self.ask_button = tk.Button(row, text="Ask", command=lambda: self.ask(False),
                                    bg="#e8873d", fg="white", activebackground="#d96e25",
                                    relief="flat", font=("Segoe UI", 9, "bold"), padx=10)
        self.ask_button.pack(side="left", padx=(6, 0), ipady=4)
        self.screen_button = tk.Button(self.chat, text="📷  Check my screen",
                                       command=lambda: self.ask(True), relief="flat",
                                       bg="#f5d3ae", fg="#633719", activebackground="#efbd8e",
                                       font=("Segoe UI", 9, "bold"))
        self.screen_button.pack(fill="x", pady=(7, 0), ipady=5)

        checks = tk.Frame(self.chat, bg="#fff8ec")
        checks.pack(fill="x", pady=(8, 0))
        tk.Label(checks, text="Local SQL checks (DuckDB)", bg="#fff8ec", fg="#633719",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        check_buttons = tk.Frame(checks, bg="#fff8ec")
        check_buttons.pack(fill="x", pady=(3, 0))
        self.sql_button = tk.Button(check_buttons, text="Pick SQL", command=self._pick_sql,
                                    relief="flat", bg="#ead9c7", fg="#633719",
                                    font=("Segoe UI", 8, "bold"), padx=7)
        self.sql_button.pack(side="left", fill="x", expand=True, ipady=3)
        self.csv_button = tk.Button(check_buttons, text="Pick CSV folder", command=self._pick_csv_folder,
                                    relief="flat", bg="#ead9c7", fg="#633719",
                                    font=("Segoe UI", 8, "bold"), padx=7)
        self.csv_button.pack(side="left", fill="x", expand=True, padx=(5, 0), ipady=3)
        self.run_checks_button = tk.Button(checks, text="Run SQL checks", command=self._run_sql_checks,
                                           relief="flat", bg="#d8ead2", fg="#245b2c",
                                           font=("Segoe UI", 9, "bold"))
        self.run_checks_button.pack(fill="x", pady=(4, 0), ipady=4)
        self.sql_selection = tk.Label(checks, text="No SQL file or CSV folder selected",
                                      bg="#fff8ec", fg="#805d48", anchor="w",
                                      font=("Segoe UI", 8), wraplength=320)
        self.sql_selection.pack(fill="x", pady=(3, 0))

        self._draw_lion()

    def _draw_lion(self) -> None:
        c = self.lion_canvas
        c.delete("all")
        c.create_oval(82, 188, 250, 208, fill="#efd9c1", outline="")
        mane = "#c76b2d"
        c.create_oval(78, 17, 252, 178, fill=mane, outline="#8d451f", width=3)
        c.create_oval(82, 35, 125, 78, fill="#f3b15d", outline="#8d451f", width=3)
        c.create_oval(205, 35, 248, 78, fill="#f3b15d", outline="#8d451f", width=3)
        c.create_oval(105, 38, 225, 157, fill="#f8c878", outline="#8d451f", width=3)
        c.create_oval(124, 107, 206, 158, fill="#ffe0a3", outline="#b8632f", width=2)
        if time.monotonic() < self.blink_until:
            c.create_line(133, 88, 151, 88, fill="#47271e", width=3)
            c.create_line(179, 88, 197, 88, fill="#47271e", width=3)
        else:
            c.create_oval(135, 80, 151, 98, fill="#37221c", outline="")
            c.create_oval(179, 80, 195, 98, fill="#37221c", outline="")
            c.create_oval(139, 83, 143, 87, fill="white", outline="")
            c.create_oval(183, 83, 187, 87, fill="white", outline="")
        c.create_polygon(158, 106, 172, 106, 165, 115, fill="#6d3626", outline="")
        c.create_arc(145, 109, 185, 137, start=200, extent=140, style="arc", outline="#6d3626", width=2)
        c.create_rectangle(111, 157, 219, 184, fill="#4c7393", outline="#31536e", width=2)
        c.create_polygon(95, 185, 235, 185, 246, 195, 84, 195, fill="#31536e", outline="")
        paw_y = 171 + (self.thinking_frame % 2) * 3
        c.create_oval(121, paw_y, 151, paw_y + 22, fill="#f8c878", outline="#8d451f", width=2)
        c.create_oval(179, 171 + ((self.thinking_frame + 1) % 2) * 3, 209,
                      193 + ((self.thinking_frame + 1) % 2) * 3, fill="#f8c878",
                      outline="#8d451f", width=2)
        if self.busy:
            c.create_text(269, 37, text="…", fill="#e8873d", font=("Segoe UI", 24, "bold"))

    def _animate(self) -> None:
        self.thinking_frame += 1
        if self.thinking_frame % 32 == 0:
            self.blink_until = time.monotonic() + 0.16
        self._draw_lion()
        self.root.after(120, self._animate)

    def _start_drag(self, event: tk.Event) -> None:
        self.drag_origin = (event.x_root, event.y_root)
        self.drag_moved = False

    def _drag(self, event: tk.Event) -> None:
        if not self.drag_origin:
            return
        ox, oy = self.drag_origin
        if abs(event.x_root - ox) + abs(event.y_root - oy) > 5:
            self.drag_moved = True
        self.root.geometry(f"+{event.x_root - ox + self.root.winfo_x()}+{event.y_root - oy + self.root.winfo_y()}")

    def _finish_drag(self, _event: tk.Event) -> None:
        if not self.drag_moved:
            self._open_chat()
        self.drag_origin = None

    def _open_chat(self) -> None:
        if not self.chat.winfo_ismapped():
            self.chat.pack(fill="both", expand=True, padx=14, pady=(6, 12))
            self.root.minsize(330, 650)
            self.root.geometry(f"360x650+{self.root.winfo_x()}+{self.root.winfo_y()}")
        self.question.focus_set()

    def _append(self, speaker: str, text: str) -> None:
        self.transcript.configure(state="normal")
        self.transcript.insert("end", f"{speaker}: {text}\n\n")
        self.transcript.configure(state="disabled")
        self.transcript.see("end")

    def _pick_sql(self) -> None:
        selected = filedialog.askopenfilename(title="Choose a SQL file", filetypes=[("SQL files", "*.sql"), ("All files", "*.*")])
        if selected:
            self.sql_path = selected
            self._update_sql_selection()

    def _pick_csv_folder(self) -> None:
        selected = filedialog.askdirectory(title="Choose the folder containing CSV files")
        if selected:
            self.csv_folder = selected
            self._update_sql_selection()

    def _update_sql_selection(self) -> None:
        sql_name = os.path.basename(self.sql_path) if self.sql_path else "no SQL file"
        csv_name = os.path.basename(self.csv_folder.rstrip("\\/")) if self.csv_folder else "no CSV folder"
        self.sql_selection.configure(text=f"SQL: {sql_name} | CSVs: {csv_name}")

    def _run_sql_checks(self) -> None:
        if self.busy:
            return
        if not self.sql_path or not self.csv_folder:
            self._append("Notice", "Choose both a SQL file and a CSV folder first.")
            return
        self._set_busy(True)
        threading.Thread(target=self._run_sql_checks_worker, args=(self.sql_path, self.csv_folder), daemon=True).start()

    def _run_sql_checks_worker(self, sql_path: str, csv_folder: str) -> None:
        try:
            self.events.put(("sql", format_findings(analyze_sql_file(sql_path, csv_folder))))
        except Exception as exc:
            self.events.put(("error", f"SQL checks could not run: {exc}"))

    def ask(self, include_screen: bool) -> None:
        if self.busy:
            return
        question = self.question.get().strip() or "Please inspect the screen and point out any data or code errors."
        self.question.delete(0, "end")
        self._append("You", question + (" [screen attached]" if include_screen else ""))
        self.history.append(("user", question))
        if not include_screen and re.fullmatch(r"(?:hi|hey|hello|hiya|yo)[!.?,\s]*", question.lower()):
            reply = "Hi! Ask me about SQL, Python, DAX, Power Query, or click Check my screen."
            self.history.append(("assistant", reply))
            self._append("Lion", reply)
            return
        self._set_busy(True)
        if include_screen:
            self.root.withdraw()
            self.root.after(75, lambda: self._capture_screen_and_start(question))
        else:
            self._start_codex_request(question, None)

    def _capture_screen_and_start(self, question: str) -> None:
        temp_path: str | None = None
        try:
            from PIL import ImageGrab
            image = ImageGrab.grab(all_screens=False)
            with tempfile.NamedTemporaryFile(prefix="datacode_", suffix=".png", delete=False) as file:
                temp_path = file.name
            image.save(temp_path, "PNG")
        except Exception as exc:
            self.events.put(("error", f"Could not capture the screen: {exc}. Install Pillow with: python -m pip install pillow"))
        finally:
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self.root.lift()
        if temp_path:
            self._start_codex_request(question, temp_path)
        else:
            self._set_busy(False)

    def _start_codex_request(self, question: str, image_path: str | None) -> None:
        threading.Thread(target=self._run_codex, args=(question, image_path), daemon=True).start()

    def _run_codex(self, question: str, image_path: str | None) -> None:
        temp_path = image_path
        try:
            image_note = " An image of the user's screen is attached. Inspect every visible editor or pane; ignore empty editors and analyze the non-empty code." if temp_path else ""
            context = "\n".join(f"{role}: {text}" for role, text in self.history[-8:])
            prompt = (
                "You are DataCode Co-Pilot, a concise desktop coding assistant. Identify errors in SQL, Python, DAX, or Power Query, "
                "suggest fixes, and do not execute commands or edit files. Keep the response short: one Problem line, then Corrected code.\n\n"
                f"Recent conversation:\n{context}\n\nCurrent question: {question}.{image_note}"
            )
            codex_path = shutil.which("codex")
            if not codex_path:
                self.events.put(("error", "Codex is missing from PATH. Install Codex CLI and reopen this app."))
                return
            args = [codex_path, "exec", "--ephemeral", "--skip-git-repo-check", "-c", 'model_reasoning_effort="low"', "-s", "read-only", "--color", "never"]
            if temp_path:
                args += ["--image", temp_path]
            result = subprocess.run(args, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                    timeout=CODEX_TIMEOUT_SECONDS, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            output, error = (result.stdout or "").strip(), (result.stderr or "").strip()
            if result.returncode != 0:
                detail = error or output or f"Codex exited with code {result.returncode}."
                lower = detail.lower()
                if "limit" in lower or "usage" in lower or "quota" in lower:
                    detail = "Codex usage limit reached. Please try again later or check your Codex account."
                elif "not recognized" in lower or "not found" in lower or "no such file" in lower:
                    detail = "Codex is missing from PATH. Install Codex CLI and reopen this app."
                self.events.put(("error", detail))
            elif output:
                self.events.put(("answer", output))
            else:
                self.events.put(("error", "Codex returned no answer. Please try again."))
        except FileNotFoundError:
            self.events.put(("error", "Codex is missing from PATH. Install Codex CLI and reopen this app."))
        except subprocess.TimeoutExpired:
            self.events.put(("error", "Codex took too long to reply. Please try again."))
        except Exception as exc:
            self.events.put(("error", f"Could not contact Codex: {exc}"))
        finally:
            if temp_path:
                if self.keep_screenshot:
                    print(f"Kept screenshot: {temp_path}", flush=True)
                else:
                    try:
                        os.remove(temp_path)
                    except OSError:
                        pass

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        for name in ("ask_button", "screen_button", "sql_button", "csv_button", "run_checks_button"):
            widget = getattr(self, name, None)
            if widget and widget.winfo_exists():
                widget.configure(state=state)
        if busy:
            self.thinking_started = time.monotonic()
            self._update_elapsed()
        else:
            self.thinking_started = None
            if self.elapsed_after_id:
                self.root.after_cancel(self.elapsed_after_id)
                self.elapsed_after_id = None
            self.status.configure(text="Click the lion to ask a question")

    def _update_elapsed(self) -> None:
        if not self.busy or self.thinking_started is None:
            return
        self.status.configure(text=f"Thinking… {time.monotonic() - self.thinking_started:.1f}s")
        self.elapsed_after_id = self.root.after(100, self._update_elapsed)

    def _poll_events(self) -> None:
        try:
            while True:
                kind, text = self.events.get_nowait()
                if kind == "answer":
                    self.history.append(("assistant", text))
                    self._append("Lion", text)
                elif kind == "sql":
                    self._append("SQL checks", text)
                else:
                    self._append("Notice", text)
                self._set_busy(False)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_events)

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=APP_TITLE)
    parser.add_argument("--keep-screenshot", action="store_true", help="keep the one-click screen capture and print its temporary path")
    args = parser.parse_args()
    DataCodeCopilot(keep_screenshot=args.keep_screenshot).run()
