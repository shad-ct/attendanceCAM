import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.environ.get('ATTENDANCE_DB', 'data/attendance.db'))

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db

def init_db():
    with connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS classes(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS students(id INTEGER PRIMARY KEY, roll_no TEXT NOT NULL UNIQUE, name TEXT NOT NULL, class_id INTEGER NOT NULL REFERENCES classes(id), division TEXT, department TEXT, consent_at TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS photos(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE, path TEXT NOT NULL, quality REAL);
        CREATE TABLE IF NOT EXISTS embeddings(student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE, vector BLOB NOT NULL, PRIMARY KEY(student_id, vector));
        CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, ended_at TEXT, status TEXT NOT NULL DEFAULT 'active');
        CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE, session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, timestamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, confidence REAL NOT NULL, status TEXT NOT NULL DEFAULT 'pending', UNIQUE(student_id, session_id));
        CREATE TABLE IF NOT EXISTS review_events(id INTEGER PRIMARY KEY, session_id INTEGER REFERENCES sessions(id), track_id TEXT, label TEXT NOT NULL, confidence REAL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        ''')
