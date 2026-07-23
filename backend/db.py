import os,sqlite3
from pathlib import Path
DB=Path(os.getenv('FOOTBALL_DB_PATH',str(Path(__file__).with_name('football.db'))))
SCHEMA='''
CREATE TABLE IF NOT EXISTS matches(id INTEGER PRIMARY KEY,match_no TEXT,league TEXT,home_team TEXT,away_team TEXT,match_time TEXT,status TEXT,home_odds REAL,draw_odds REAL,away_odds REAL,result TEXT,score TEXT);
CREATE TABLE IF NOT EXISTS recommendations(id INTEGER PRIMARY KEY,date TEXT UNIQUE,match1_id INTEGER,match2_id INTEGER,total_odds REAL,predict_probability REAL,recommend_score REAL,status TEXT,updated_at TEXT);
CREATE TABLE IF NOT EXISTS recommendation_details(id INTEGER PRIMARY KEY,recommend_id INTEGER,match_id INTEGER,pick TEXT,probability REAL,odds REAL,reason TEXT,home_prob REAL,draw_prob REAL,away_prob REAL,ai_score REAL);
CREATE TABLE IF NOT EXISTS statistics(date TEXT PRIMARY KEY,hit INTEGER,profit REAL,roi REAL,win_rate REAL);
CREATE TABLE IF NOT EXISTS recommendation_reports(id INTEGER PRIMARY KEY,recommend_id INTEGER UNIQUE,model TEXT,content TEXT,created_at TEXT);
CREATE TABLE IF NOT EXISTS task_logs(id INTEGER PRIMARY KEY AUTOINCREMENT,task_name TEXT,status TEXT,attempt INTEGER,started_at TEXT,finished_at TEXT,message TEXT,details TEXT);
'''
def conn():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
def init_db():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with conn() as c:
        c.executescript(SCHEMA)
        # Repair two fixtures removed by the old calendar-day cleanup. They
        # belonged to the 2026-07-22 business day but kicked off after midnight.
        c.executemany('''INSERT OR IGNORE INTO matches
            (id,match_no,league,home_team,away_team,match_time,status)
            VALUES(?,?,?,?,?,?,?)''',[
            (2040590,'周三207','巴甲','沙佩科恩斯','弗拉门戈','2026-07-23 08:30','pending'),
            (2040592,'周三209','美职联','洛杉矶FC','皇家盐湖城','2026-07-23 10:30','pending'),
        ])
