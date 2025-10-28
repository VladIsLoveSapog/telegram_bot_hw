import aiosqlite

# Зададим имя базы данных
DB_NAME = 'quiz_bot.db'


async def get_quiz_index(user_id):
     # Подключаемся к базе данных
     async with aiosqlite.connect(DB_NAME) as db:
        # Получаем запись для заданного пользователя
        async with db.execute('SELECT question_index FROM quiz_state WHERE user_id = (?)', (user_id, )) as cursor:
            # Возвращаем результат
            results = await cursor.fetchone()
            if results is not None:
                return results[0]
            else:
                return 0

async def set_quiz_state(user_id: int, question_index: int | None = None, correct_count: int | None = None):
    """
    Обновляет одну или обе колонки состояния.
    """
    async with aiosqlite.connect(DB_NAME) as db:
        # Убедимся, что запись существует
        await db.execute(
            "INSERT OR IGNORE INTO quiz_state(user_id, question_index, correct_count) VALUES (?, 0, 0)",
            (user_id,)
        )

        if question_index is not None and correct_count is not None:
            await db.execute(
                "UPDATE quiz_state SET question_index = ?, correct_count = ? WHERE user_id = ?",
                (question_index, correct_count, user_id)
            )
        elif question_index is not None:
            await db.execute(
                "UPDATE quiz_state SET question_index = ? WHERE user_id = ?",
                (question_index, user_id)
            )
        elif correct_count is not None:
            await db.execute(
                "UPDATE quiz_state SET correct_count = ? WHERE user_id = ?",
                (correct_count, user_id)
            )

        await db.commit()

async def get_correct_count(user_id: int) -> int:
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute('SELECT correct_count FROM quiz_state WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def update_quiz_index(user_id, index):
    # Создаем соединение с базой данных (если она не существует, она будет создана)
    async with aiosqlite.connect(DB_NAME) as db:
        # Вставляем новую запись или заменяем ее, если с данным user_id уже существует
        await db.execute('INSERT OR REPLACE INTO quiz_state (user_id, question_index) VALUES (?, ?)', (user_id, index))
        # Сохраняем изменения
        await db.commit()


async def save_last_result(user_id: int, last_correct: int, last_total: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
            INSERT INTO quiz_results(user_id, last_correct, last_total)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                last_correct=excluded.last_correct,
                last_total=excluded.last_total
        """, (user_id, last_correct, last_total))
        await db.commit()


async def get_last_result(user_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute(
            "SELECT last_correct, last_total FROM quiz_results WHERE user_id = ?",
            (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return (row[0], row[1]) if row else None

async def create_table():
    """
    Таблицы:
      - quiz_state(user_id PK, question_index INT, correct_count INT)
      - quiz_results(user_id PK, last_correct INT, last_total INT)
    """
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS quiz_state (
                user_id INTEGER PRIMARY KEY,
                question_index INTEGER DEFAULT 0,
                correct_count INTEGER DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS quiz_results (
                user_id INTEGER PRIMARY KEY,
                last_correct INTEGER DEFAULT 0,
                last_total INTEGER DEFAULT 0
            )
        """)
                # На случай старой схемы без correct_count:
        try:
            await db.execute("ALTER TABLE quiz_state ADD COLUMN correct_count INTEGER DEFAULT 0")
        except Exception:
            pass  # колонка уже есть
        await db.commit()
