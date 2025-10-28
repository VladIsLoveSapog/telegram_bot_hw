
import logging
from aiogram import Bot, Dispatcher, types
from aiogram.filters.command import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram import F
from db import *
from quiz import *

# Включаем логирование, чтобы не пропустить важные сообщения
logging.basicConfig(level=logging.INFO)

# Замените "YOUR_BOT_TOKEN" на токен, который вы получили от BotFather
API_TOKEN = 'YOUR_TOKEN'

# Объект бота
bot = Bot(token=API_TOKEN)
# Диспетчер
dp = Dispatcher()

def generate_options_keyboard(answer_options):
    """
    Каждой кнопке шлём индекс варианта: 'ans:{idx}'
    """
    builder = InlineKeyboardBuilder()
    for i, option in enumerate(answer_options):
        builder.add(
            types.InlineKeyboardButton(
                text=option,
                callback_data=f"ans:{i}"
            )
        )
    builder.adjust(1)
    return builder.as_markup()

async def render_question(message: types.Message, user_id: int):
    """
    Отправить текущий вопрос с инлайн-кнопками.
    """
    q_idx = await get_quiz_index(user_id)
    question = quiz_data[q_idx]['question']
    options = quiz_data[q_idx]['options']
    kb = generate_options_keyboard(options)
    await message.answer(question, reply_markup=kb)


async def start_new_quiz(message: types.Message):
    """
    Начать новую попытку: сбросить индекс и счётчик правильных ответов.
    """
    user_id = message.from_user.id
    await set_quiz_state(user_id, question_index=0, correct_count=0)
    await message.answer("Давайте начнем квиз!")
    await render_question(message, user_id)


async def append_user_answer_and_hide_kb(callback: types.CallbackQuery, answer_text: str):
    """
    Заменить текст исходного сообщения: добавить строку 'Ваш ответ: ...' и убрать инлайн-кнопки.
    """
    original = callback.message.text or ""
    new_text = f"{original}\n\nВаш ответ: {answer_text}"
    await callback.bot.edit_message_text(
        chat_id=callback.from_user.id,
        message_id=callback.message.message_id,
        text=new_text,
        reply_markup=None
    )


async def proceed_next_or_finish(message: types.Message, user_id: int):
    """
    Перейти к следующему вопросу или завершить квиз.
    При завершении сохранить последний результат и показать его.
    """
    q_idx = await get_quiz_index(user_id)
    next_idx = q_idx + 1
    total_questions = len(quiz_data)

    if next_idx < total_questions:
        await set_quiz_state(user_id, question_index=next_idx)  # корректный индекс, счётчик не трогаем
        await render_question(message, user_id)
    else:
        # Завершение: сохраняем последний результат и показываем статистику
        correct = await get_correct_count(user_id)
        await save_last_result(user_id, last_correct=correct, last_total=total_questions)
        await message.answer(f"Это был последний вопрос. Квиз завершен!\n"
                             f"Ваш результат: {correct}/{total_questions}.\n"
                             f"Посмотреть позже: /stats")


@dp.callback_query(F.data.startswith("ans:"))
async def handle_answer(callback: types.CallbackQuery):
    user_id = callback.from_user.id

    # Текущее состояние
    q_idx = await get_quiz_index(user_id)
    options = quiz_data[q_idx]['options']
    correct_idx = quiz_data[q_idx]['correct_option']

    # Индекс выбранного варианта из callback_data
    try:
        selected_idx = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        await callback.answer("Не удалось распознать ответ.")
        return

    selected_text = options[selected_idx]
    await append_user_answer_and_hide_kb(callback, selected_text)

    # Фидбек + апдейт счётчика
    if selected_idx == correct_idx:
        await callback.message.answer("Верно!")
        # +1 к правильным ответам
        current_correct = await get_correct_count(user_id)
        await set_quiz_state(user_id, correct_count=current_correct + 1)
    else:
        correct_text = options[correct_idx]
        await callback.message.answer(f"Неправильно. Правильный ответ: {correct_text}")

    # Двигаемся дальше / завершаем
    await proceed_next_or_finish(callback.message, user_id)



async def clear_inline_kb(callback: types.CallbackQuery) -> None:
    """Снять inline-клавиатуру у текущего сообщения."""
    await callback.bot.edit_message_reply_markup(
        chat_id=callback.from_user.id,
        message_id=callback.message.message_id,
        reply_markup=None
    )

def format_correct_answer_text(q_index: int) -> str:
    """Вернуть текст с правильным ответом для текущего вопроса."""
    correct_option_idx = quiz_data[q_index]['correct_option']
    correct_text = quiz_data[q_index]['options'][correct_option_idx]
    return f"Неправильно. Правильный ответ: {correct_text}"


async def advance_or_finish(message: types.Message, user_id: int, next_index: int) -> None:
    """Обновить индекс вопроса и либо показать следующий вопрос, либо завершить квиз."""
    await update_quiz_index(user_id, next_index)
    if next_index < len(quiz_data):
        await get_question(message, user_id)
    else:
        await message.answer("Это был последний вопрос. Квиз завершен!")



async def handle_answer(callback: types.CallbackQuery, is_correct: bool) -> None:
    """
    Универсальная обработка ответа:
    - скрыть клавиатуру
    - отправить фидбек (верно/неверно)
    - перейти к следующему вопросу или завершить
    """
    await clear_inline_kb(callback)

    user_id = callback.from_user.id
    current_index = await get_quiz_index(user_id)

    if is_correct:
        await callback.message.answer("Верно!")
    else:
        await callback.message.answer(format_correct_answer_text(current_index))

    next_index = current_index + 1
    await advance_or_finish(callback.message, user_id, next_index)


@dp.callback_query(F.data == "right_answer")
async def right_answer(callback: types.CallbackQuery):
    await handle_answer(callback, is_correct=True)


@dp.callback_query(F.data == "wrong_answer")
async def wrong_answer(callback: types.CallbackQuery):
    await handle_answer(callback, is_correct=False)


# Хэндлер на команду /start
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    builder = ReplyKeyboardBuilder()
    builder.add(types.KeyboardButton(text="Начать игру"))
    await message.answer("Добро пожаловать в квиз!", reply_markup=builder.as_markup(resize_keyboard=True))


async def get_question(message, user_id):

    # Получение текущего вопроса из словаря состояний пользователя
    current_question_index = await get_quiz_index(user_id)
    correct_index = quiz_data[current_question_index]['correct_option']
    opts = quiz_data[current_question_index]['options']
    kb = generate_options_keyboard(opts, opts[correct_index])
    await message.answer(f"{quiz_data[current_question_index]['question']}", reply_markup=kb)



async def start_new_quiz(message: types.Message):
    """
    Начать новую попытку: сбросить индекс и счётчик правильных ответов.
    """
    user_id = message.from_user.id
    await set_quiz_state(user_id, question_index=0, correct_count=0)
    await message.answer("Давайте начнем квиз!")
    await render_question(message, user_id)


# Хэндлер на команду /quiz
@dp.message(F.text=="Начать игру")
@dp.message(Command("quiz"))
async def cmd_quiz(message: types.Message):

    await message.answer(f"Давайте начнем квиз!")
    await start_new_quiz(message)


@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    user_id = message.from_user.id
    res = await get_last_result(user_id)
    if res is None:
        await message.answer("Пока нет сохранённых результатов. Пройдите квиз: /quiz")
    else:
        last_correct, last_total = res
        await message.answer(f"Ваш последний результат: {last_correct}/{last_total}")
