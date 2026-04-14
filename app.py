import os
import random
import pandas as pd
from flask import Flask, render_template, request, jsonify
from datetime import datetime

app = Flask(__name__)

# ==================== ПУТИ К ФАЙЛАМ ====================
# Укажите свои актуальные пути к файлам (можно изменить при необходимости)
DICT_EN_PATH = r'D:\__PET_PROJECT\ENGLISH APP\_WORK\dict_v2\dict_en.xlsx'
DICT_TRANSLATE_PATH = r'D:\__PET_PROJECT\ENGLISH APP\_WORK\dict_v2\dict_translate.xlsx'
DICT_PERSONAL_PATH = r'D:\__PET_PROJECT\ENGLISH APP\_WORK\dict_v2\dict_personal.xlsx'
LOG_PATH = r'D:\__PET_PROJECT\ENGLISH APP\_WORK\dict_v2\study_log.xlsx'
COLLECTIONS_PATH = r'D:\__PET_PROJECT\ENGLISH APP\_WORK\dict_v2\collections.xlsx'
COLLECT_WORD_PATH = r'D:\__PET_PROJECT\ENGLISH APP\_WORK\dict_v2\collect_word.xlsx'

# ==================== ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ ====================
dict_en_df = None
dict_translate_df = None
dict_personal_df = None
log_df = None
collections_df = None

# ==================== ЗАГРУЗКА ДАННЫХ ====================
def load_data():
    global dict_en_df, dict_translate_df, dict_personal_df, log_df
    dict_en_df = pd.read_excel(DICT_EN_PATH)
    dict_translate_df = pd.read_excel(DICT_TRANSLATE_PATH)

    if os.path.exists(DICT_PERSONAL_PATH):
        dict_personal_df = pd.read_excel(DICT_PERSONAL_PATH)
        if 'date add' in dict_personal_df.columns:
            dict_personal_df.rename(columns={'date add': 'date_add'}, inplace=True)
    else:
        dict_personal_df = pd.DataFrame(columns=['id', 'word_en', 'word_ru', 'rank', 'learned', 'date_add'])

    # Приведение типов
    dict_personal_df['id'] = dict_personal_df['id'].astype(str)
    dict_personal_df['word_en'] = dict_personal_df['word_en'].astype(str)
    dict_personal_df['word_ru'] = dict_personal_df['word_ru'].astype(str)
    dict_personal_df['rank'] = pd.to_numeric(dict_personal_df['rank'], errors='coerce').fillna(0).astype(int)
    dict_personal_df['learned'] = pd.to_numeric(dict_personal_df['learned'], errors='coerce').fillna(0).astype(int)
    dict_personal_df['date_add'] = dict_personal_df['date_add'].astype(str)

    if os.path.exists(LOG_PATH):
        log_df = pd.read_excel(LOG_PATH)
        if 'is_correct' not in log_df.columns:
            log_df['is_correct'] = False
    else:
        log_df = pd.DataFrame(columns=['timestamp', 'direction', 'id', 'question_word', 'correct_answer', 'options', 'is_correct'])

def save_personal():
    global dict_personal_df
    cols = ['id', 'word_en', 'word_ru', 'rank', 'learned', 'date_add']
    dict_personal_df = dict_personal_df[cols].sort_values(['word_en', 'rank'])
    dict_personal_df.to_excel(DICT_PERSONAL_PATH, index=False)

def save_log():
    global log_df
    log_df.to_excel(LOG_PATH, index=False)

def save_collections():
    global collections_df
    collections_df.to_excel(COLLECTIONS_PATH, index=False)

def init_collections():
    global collections_df
    if os.path.exists(COLLECTIONS_PATH):
        collections_df = pd.read_excel(COLLECTIONS_PATH)
    else:
        collections_df = pd.DataFrame(columns=['id', 'name', 'set_type', 'description', 'words'])
        default = pd.DataFrame([{
            'id': 1,
            'name': 'Топ 5 слов',
            'set_type': 'preset',
            'description': 'Самые популярные слова для начала',
            'words': 'speak,say,talk'
        }])
        collections_df = pd.concat([collections_df, default], ignore_index=True)
        save_collections()



# ==================== ИНИЦИАЛИЗАЦИЯ ====================
load_data()
init_collections()

# ==================== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ДЛЯ КАРТОЧЕК ====================
def shuffle_no_consecutive(items, key_func):
    random.shuffle(items)
    for i in range(1, len(items)):
        if key_func(items[i]) == key_func(items[i-1]):
            for j in range(i+1, len(items)):
                if key_func(items[j]) != key_func(items[i-1]):
                    items[i], items[j] = items[j], items[i]
                    break
    return items

def build_session(records, max_cards=5, max_per_word=2):
    from collections import defaultdict
    groups = defaultdict(list)
    for rec in records:
        groups[rec['word_en']].append(rec)
    selected = []
    for word, recs in groups.items():
        chosen = random.sample(recs, min(len(recs), max_per_word))
        selected.extend(chosen)
    selected = shuffle_no_consecutive(selected, lambda x: x['word_en'])
    if len(selected) > max_cards:
        selected = selected[:max_cards]
    return selected

# ==================== МАРШРУТЫ И API ====================
@app.route('/')
def index():
    return render_template('dictionary.html')

@app.route('/api/words')
def get_words():
    words = dict_en_df['word_en'].dropna().unique().tolist()
    return jsonify(words)

@app.route('/api/word/<word>')
def get_word(word):
    translations = dict_translate_df[dict_translate_df['word_en'] == word].copy()
    if translations.empty:
        return jsonify({'error': 'Word not found'}), 404
    translations = translations.drop_duplicates(subset=['word_ru', 'rank'])
    translations = translations.sort_values('rank')
    result = {
        'word_en': word,
        'translations': translations[['word_ru', 'rank']].to_dict(orient='records')
    }
    return jsonify(result)

@app.route('/api/personal/add', methods=['POST'])
def add_to_personal():
    data = request.json
    word_en = data.get('word_en')
    selected_ranks = data.get('ranks', [])
    if not word_en or not selected_ranks:
        return jsonify({'error': 'No word or ranks provided'}), 400

    global dict_personal_df
    added = 0
    for rank in selected_ranks:
        trans_row = dict_translate_df[(dict_translate_df['word_en'] == word_en) & (dict_translate_df['rank'] == rank)]
        if trans_row.empty:
            continue
        word_ru = trans_row.iloc[0]['word_ru']
        existing = dict_personal_df[(dict_personal_df['word_en'] == word_en) & (dict_personal_df['rank'] == rank)]
        if not existing.empty:
            continue
        new_id = f"{word_en}_{rank}"
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        new_row = pd.DataFrame([{
            'id': new_id,
            'word_en': word_en,
            'word_ru': word_ru,
            'rank': rank,
            'learned': 1,
            'date_add': now_str
        }])
        dict_personal_df = pd.concat([dict_personal_df, new_row], ignore_index=True)
        added += 1

    if added > 0:
        save_personal()
        return jsonify({'success': True, 'added': added})
    else:
        return jsonify({'success': False, 'message': 'No new translations added'})

@app.route('/personal')
def personal():
    return render_template('personal.html')

@app.route('/api/personal/words')
def get_personal_words():
    records = dict_personal_df.to_dict(orient='records')
    return jsonify(records)

@app.route('/api/dictionary_table')
def dictionary_table():
    global dict_en_df, dict_translate_df, dict_personal_df, log_df
    if dict_en_df is None:
        return jsonify([])

    first_translations = dict_translate_df.sort_values('rank').drop_duplicates(subset=['word_en'], keep='first')
    first_trans_dict = dict(zip(first_translations['word_en'], first_translations['word_ru']))

    personal_words_set = set(dict_personal_df['word_en'].unique())

    if log_df is not None and not log_df.empty:
        log_df['is_correct'] = log_df['is_correct'].astype(bool)
        log_with_word = log_df.merge(dict_personal_df[['id', 'word_en']], on='id', how='left')
        stats = log_with_word.groupby('word_en').agg(
            total=('is_correct', 'count'),
            correct=('is_correct', 'sum')
        ).reset_index()
        stats['cr_percent'] = (stats['correct'] / stats['total'] * 100).fillna(0).round(1)
        cr_dict = dict(zip(stats['word_en'], stats['cr_percent']))
    else:
        cr_dict = {}

    result = []
    all_words = dict_en_df['word_en'].dropna().unique().tolist()
    for word in all_words:
        ru = first_trans_dict.get(word, '')
        in_personal = word in personal_words_set
        cr = cr_dict.get(word, 0.0) if in_personal else None
        result.append({
            'word_en': word,
            'word_ru': ru,
            'in_personal': in_personal,
            'cr_percent': cr
        })
    return jsonify(result)

@app.route('/study')
def study():
    return render_template('study.html')

@app.route('/study_ru_en')
def study_ru_en():
    return render_template('study_ru_en.html')

@app.route('/api/study/session')
def study_session():
    global dict_personal_df
    if dict_personal_df.empty:
        return jsonify({'error': 'No words in personal dictionary'}), 404

    all_records = dict_personal_df.to_dict(orient='records')
    session_records = build_session(all_records, max_cards=5, max_per_word=2)

    cards = []
    for record in session_records:
        word_en = record['word_en']
        correct_ru = record['word_ru']

        other_records = [r for r in all_records if r['word_en'] != word_en]
        if len(other_records) < 3:
            other_records = [r for r in all_records if r['id'] != record['id']]

        other_ru_list = list(set([r['word_ru'] for r in other_records]))
        random.shuffle(other_ru_list)
        wrong_options = other_ru_list[:3]

        while len(wrong_options) < 3:
            wrong_options.append("???")

        options = wrong_options + [correct_ru]
        random.shuffle(options)

        options_with_ids = []
        options_with_ids.append({'id': record['id'], 'text': correct_ru})
        for opt in wrong_options:
            found = next((r for r in all_records if r['word_ru'] == opt and r['word_en'] != word_en), None)
            if found:
                options_with_ids.append({'id': found['id'], 'text': opt})
            else:
                options_with_ids.append({'id': None, 'text': opt})

        cards.append({
            'id': record['id'],
            'word_en': word_en,
            'correct': correct_ru,
            'options': options,
            'options_with_ids': options_with_ids
        })
    return jsonify(cards)

@app.route('/api/study/session_ru_en')
def study_session_ru_en():
    global dict_personal_df
    if dict_personal_df.empty:
        return jsonify({'error': 'No words in personal dictionary'}), 404

    all_records = dict_personal_df.to_dict(orient='records')
    session_records = build_session(all_records, max_cards=5, max_per_word=2)

    cards = []
    for record in session_records:
        word_ru = record['word_ru']
        correct_en = record['word_en']

        other_records = [r for r in all_records if r['word_en'] != record['word_en']]
        if len(other_records) < 3:
            other_records = [r for r in all_records if r['id'] != record['id']]

        other_en_list = list(set([r['word_en'] for r in other_records]))
        random.shuffle(other_en_list)
        wrong_options = other_en_list[:3]

        while len(wrong_options) < 3:
            wrong_options.append("???")

        options = wrong_options + [correct_en]
        random.shuffle(options)

        options_with_ids = []
        options_with_ids.append({'id': record['id'], 'text': correct_en})
        for opt in wrong_options:
            found = next((r for r in all_records if r['word_en'] == opt), None)
            if found:
                options_with_ids.append({'id': found['id'], 'text': opt})
            else:
                options_with_ids.append({'id': None, 'text': opt})

        cards.append({
            'id': record['id'],
            'word_ru': word_ru,
            'correct': correct_en,
            'options': options,
            'options_with_ids': options_with_ids
        })
    return jsonify(cards)

@app.route('/api/log/add', methods=['POST'])
def add_log():
    data = request.json
    global log_df
    new_row = pd.DataFrame([{
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'direction': data.get('direction'),
        'id': data.get('id'),
        'question_word': data.get('question_word'),
        'correct_answer': data.get('correct_answer'),
        'options': data.get('options'),
        'is_correct': data.get('is_correct')
    }])
    log_df = pd.concat([log_df, new_row], ignore_index=True)
    save_log()
    return jsonify({'success': True})

@app.route('/logs')
def logs():
    return render_template('logs.html')

@app.route('/api/logs')
def get_logs():
    records = log_df.to_dict(orient='records')
    return jsonify(records)

@app.route('/progress')
def progress():
    return render_template('progress.html')

@app.route('/api/progress')
def get_progress():
    global dict_personal_df, log_df
    if dict_personal_df.empty:
        return jsonify({'groups': [], 'details': []})

    log_df['is_correct'] = log_df['is_correct'].astype(bool)
    stats_by_id = log_df.groupby('id').agg(
        total_attempts=('is_correct', 'count'),
        correct_attempts=('is_correct', 'sum')
    ).reset_index()

    merged = dict_personal_df.merge(stats_by_id, on='id', how='left')
    merged.fillna({'total_attempts': 0, 'correct_attempts': 0}, inplace=True)
    merged['success_rate'] = (merged['correct_attempts'] / merged['total_attempts'] * 100).fillna(0).round(1)

    details = merged[['word_en', 'word_ru', 'total_attempts', 'correct_attempts', 'success_rate']].to_dict(orient='records')

    groups = merged.groupby('word_en').agg(
        total_attempts=('total_attempts', 'sum'),
        correct_attempts=('correct_attempts', 'sum'),
        success_rate=('success_rate', 'mean')
    ).reset_index()
    groups['success_rate'] = groups['success_rate'].round(1)
    groups = groups.sort_values('success_rate', ascending=True)

    return jsonify({'groups': groups.to_dict(orient='records'), 'details': details})

# ==================== КОЛЛЕКЦИИ ====================
@app.route('/collections')
def collections():
    return render_template('collections.html')


def init_collections():
    global collections_df, collect_word_df
    if os.path.exists(COLLECTIONS_PATH):
        collections_df = pd.read_excel(COLLECTIONS_PATH)
    else:
        collections_df = pd.DataFrame(columns=['id', 'name', 'cat', 'date_create', 'status'])
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        default = pd.DataFrame([{
            'id': 1,
            'name': 'Топ 5 слов',
            'cat': 'preset',
            'date_create': now,
            'status': 'active'
        }])
        collections_df = pd.concat([collections_df, default], ignore_index=True)
        save_collections()

    if os.path.exists(COLLECT_WORD_PATH):
        collect_word_df = pd.read_excel(COLLECT_WORD_PATH)
    else:
        collect_word_df = pd.DataFrame(columns=['id_collect', 'id_word'])
        save_collect_word()

def save_collections():
    global collections_df
    collections_df.to_excel(COLLECTIONS_PATH, index=False)

def save_collect_word():
    global collect_word_df
    collect_word_df.to_excel(COLLECT_WORD_PATH, index=False)

# Вызов инициализации (после load_data, до маршрутов)
init_collections()

# API для коллекций
@app.route('/api/collections')
def get_collections():
    global collections_df, collect_word_df, dict_personal_df, log_df
    if collections_df.empty:
        return jsonify([])
    result = []
    for _, row in collections_df.iterrows():
        if row['status'] != 'active':
            continue
        word_count = len(collect_word_df[collect_word_df['id_collect'] == row['id']])
        # Вычисляем CR% (средний процент успеха по словам коллекции)
        total_cr = 0.0
        valid = 0
        for _, cw in collect_word_df[collect_word_df['id_collect'] == row['id']].iterrows():
            word_id = cw['id_word']
            if log_df is not None and not log_df.empty:
                logs = log_df[log_df['id'] == word_id]
                if not logs.empty:
                    logs['is_correct'] = logs['is_correct'].astype(bool)
                    total = len(logs)
                    correct = logs['is_correct'].sum()
                    cr = (correct / total * 100) if total > 0 else 0.0
                    total_cr += cr
                    valid += 1
        avg_cr = (total_cr / valid) if valid > 0 else 0.0
        result.append({
            'id': row['id'],
            'name': row['name'],
            'set_type': row['cat'],
            'word_count': word_count,
            'cr_percent': round(avg_cr, 1)
        })
    return jsonify(result)

@app.route('/api/collections/create', methods=['POST'])
def create_collection():
    data = request.json
    name = data.get('name')
    cat = data.get('cat', 'custom')
    if not name:
        return jsonify({'error': 'Name is required'}), 400
    global collections_df
    new_id = collections_df['id'].max() + 1 if not collections_df.empty else 1
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    new_row = pd.DataFrame([{
        'id': new_id,
        'name': name,
        'cat': cat,
        'date_create': now,
        'status': 'active'
    }])
    collections_df = pd.concat([collections_df, new_row], ignore_index=True)
    save_collections()
    return jsonify({'success': True, 'id': new_id})

@app.route('/api/collections/delete/<int:col_id>', methods=['DELETE'])
def delete_collection(col_id):
    global collections_df
    idx = collections_df[collections_df['id'] == col_id].index
    if len(idx) == 0:
        return jsonify({'error': 'Collection not found'}), 404
    collections_df.loc[idx[0], 'status'] = 'deleted'
    save_collections()
    return jsonify({'success': True})

@app.route('/api/collections/<int:col_id>/words')
def get_collection_words(col_id):
    global collect_word_df, dict_personal_df
    word_ids = collect_word_df[collect_word_df['id_collect'] == col_id]['id_word'].tolist()
    if not word_ids:
        return jsonify([])
    words_info = dict_personal_df[dict_personal_df['id'].isin(word_ids)][['id', 'word_en', 'word_ru']]
    return jsonify(words_info.to_dict(orient='records'))

@app.route('/api/collections/<int:col_id>/add_word', methods=['POST'])
def add_word_to_collection(col_id):
    data = request.json
    word_id = data.get('word_id')
    if not word_id:
        return jsonify({'error': 'Word id is required'}), 400
    global collect_word_df
    if not collect_word_df[(collect_word_df['id_collect'] == col_id) & (collect_word_df['id_word'] == word_id)].empty:
        return jsonify({'success': False, 'message': 'Word already in collection'})
    new_row = pd.DataFrame([{'id_collect': col_id, 'id_word': word_id}])
    collect_word_df = pd.concat([collect_word_df, new_row], ignore_index=True)
    save_collect_word()
    return jsonify({'success': True})

@app.route('/api/collections/<int:col_id>/remove_word', methods=['POST'])
def remove_word_from_collection(col_id):
    data = request.json
    word_id = data.get('word_id')
    if not word_id:
        return jsonify({'error': 'Word id is required'}), 400
    global collect_word_df
    collect_word_df = collect_word_df[~((collect_word_df['id_collect'] == col_id) & (collect_word_df['id_word'] == word_id))]
    save_collect_word()
    return jsonify({'success': True})




# ==================== ЗАПУСК ====================
if __name__ == '__main__':
    app.run(debug=True)