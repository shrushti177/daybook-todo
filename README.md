# Taskflow — Python To-Do List Web App

A lightweight, full-featured To-Do List website built with Python's standard library (`http.server` + `sqlite3`) and a clean, responsive HTML/CSS/JavaScript frontend.

## Features

- **SQLite Persistence**: Tasks and subtasks are stored reliably in `data/todos.db`.
- **Smart Views**: Switch between **All Tasks**, **Today** (including overdue), **Upcoming**, **High Priority**, **Completed**, and dynamic **Categories**.
- **Rich Task Management**: Priorities (`High`, `Medium`, `Low`), categories, due dates with overdue/today indicators, notes, and nested subtask checklists.
- **Drag-and-Drop Reordering**: Reorder tasks manually and persist positions in SQLite.
- **Instant Search, Filtering & Sorting**: Search across titles, notes, categories, and subtasks; sort by manual order, due date, priority, newest, or title.
- **Undo on Delete & Light/Dark Theme**: Accidental deletions can be undone from the toast banner, and light/dark mode preference is saved locally.

## Running the App

```powershell
cd C:\Users\shrus\.gemini\antigravity\scratch\todo-app
python app.py
```

Then open `http://127.0.0.1:8000` in your browser.

Optional flags:

```powershell
python app.py --host 127.0.0.1 --port 8080 --db data/todos.db
```

## Running Tests

```powershell
cd C:\Users\shrus\.gemini\antigravity\scratch\todo-app
python -m unittest discover -s tests -v
```
