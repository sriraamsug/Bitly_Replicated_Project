import sqlite3

def migrate():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    # Check if the expiration column already exists
    c.execute("PRAGMA table_info(urls)")
    columns = [info[1] for info in c.fetchall()]
    if 'expiration' not in columns:
        # Add the expiration column
        c.execute("ALTER TABLE urls ADD COLUMN expiration TIMESTAMP")
        print("Added 'expiration' column to 'urls' table.")
    else:
        print("'expiration' column already exists in 'urls' table.")

    if 'deleted' not in columns:
        # Add the deleted column
        c.execute("ALTER TABLE urls ADD COLUMN deleted INTEGER DEFAULT 0")
        print("Added 'deleted' column to 'urls' table.")
    else:
        print("'deleted' column already exists in 'urls' table.")

    conn.commit()
    conn.close()

if __name__ == "__main__":
    migrate()
