import sqlite3


def count_users() -> int:
    connection = sqlite3.connect("data/app.db")
    return connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]


if __name__ == "__main__":
    print(count_users())