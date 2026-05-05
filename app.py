from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_file, flash
import os
from datetime import date, datetime
from io import BytesIO
from db import Database
from documents import generate_group_protocol_doc, generate_answer_sheet_doc
from export_excel import export_with_chart_data
from crud import (
    get_all_questions,
    get_questions_list,
    get_total_questions_count,
    get_questions_paginated,
    get_question_by_id,
    add_question,
    update_question,
    delete_question,
    reorder_question_numbers,
    get_all_categories,
    get_categories_list,
    get_category_by_id,
    add_category,
    update_category,
    delete_category
)
from stats import (
    get_charts_statistics,
    get_groups_statistics,
    get_date_statistics,
    get_overall_statistics,
    get_filter_options
)

app = Flask(__name__)
app.secret_key = os.urandom(24)

db = Database()

def get_questions():
    """ Получаем все вопросы из БД """
    if db.connect():
        result = get_questions_list(db)
        db.close()
        return result
    return []


@app.route("/")
def index():
    """Главная страница"""
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    """Вход в систему"""
    error = None
    if request.method == "POST":
        login = request.form.get("login")
        password = request.form.get("pass")
        
        if not login or not password:
            error = "Логин или пароль не может быть пустым"
        else:
            if db.connect():
                query = "SELECT id, full_name FROM admins WHERE login=%s AND password_hash=%s"
                result = db.execute_query(query, (login, password))
                if result:
                    admin = result[0]
                    db.close()
                    session["user"] = admin[1]
                    session["role"] = "admin"
                    session["admin_id"] = admin[0]
                    return redirect(url_for('admin_panel'))
                else:
                    error = "Неверный логин или пароль"
                db.close()
    
    return render_template("index.html", error=error)


@app.route("/logout")
def logout():
    """Выход из системы"""
    session.clear()
    return redirect(url_for('index'))


@app.route("/start-questionnaire", methods=["POST"])
def start_questionnaire():
    """Начало опроса - сохранение данных пользователя в сессии и переход к опроснику"""
    if session.get('role') == 'admin':
        session.clear()
        return redirect(url_for('index'))
    
    last_name = request.form.get('last_name')
    first_name = request.form.get('first_name')
    middle_name = request.form.get('middle_name')
    birth_date = request.form.get('birth_date')
    gender = request.form.get('gender')
    group_name = request.form.get('group_name')
    
    if not all([last_name, first_name, birth_date, gender]):
        return render_template("index.html", 
                             error="Пожалуйста, заполните все обязательные поля")
    
    session['user_data'] = {
        'last_name': last_name,
        'first_name': first_name,
        'middle_name': middle_name,
        'birth_date': birth_date,
        'gender': gender,
        'group_name': group_name
    }
    
    session['survey_answers'] = {}
    
    return redirect(url_for('questionnaire', page=1))


@app.route("/questionnaire", methods=["GET", "POST"])
def questionnaire():
    """Страница опросника с пагинацией"""
    if session.get('role') == 'admin':
        session.clear()
        return redirect(url_for('index'))
    
    if 'user_data' not in session or not session['user_data']:
        return redirect(url_for('index'))
    
    if not db.connect():
        return render_template("questionnaire.html",
                             current_questions=[],
                             saved_answers={},
                             page=1,
                             total_pages=1,
                             start_index=0,
                             end_index=0,
                             total_questions=0,
                             error="Ошибка подключения к базе данных")
    
    total_questions = get_total_questions_count(db)
    
    if total_questions == 0:
        db.close()
        return render_template("questionnaire.html",
                             current_questions=[],
                             saved_answers={},
                             page=1,
                             total_pages=1,
                             start_index=0,
                             end_index=0,
                             total_questions=0,
                             error="В опроснике пока нет вопросов. Пожалуйста, обратитесь к администратору.")
    
    questions_per_page = 5
    total_pages = (total_questions + questions_per_page - 1) // questions_per_page
    
    page = request.args.get('page', 1, type=int)
    if page < 1:
        page = 1
    if page > total_pages:
        page = total_pages
    
    current_questions, _, _ = get_questions_paginated(db, page, questions_per_page)
    
    start_index = (page - 1) * questions_per_page
    end_index = min(start_index + len(current_questions), total_questions)
    
    if 'survey_answers' not in session:
        session['survey_answers'] = {}
    
    if request.method == "POST":
        action = request.form.get('action')
        current_question_numbers = [q[0] for q in current_questions]
        
        for q_num in current_question_numbers:
            answer = request.form.get('q%s' % q_num)
            if answer and answer in ['+', '-']:
                session['survey_answers'][str(q_num)] = answer
        
        session.modified = True
        
        if action == 'next':
            page_answers = {}
            for q_num in current_question_numbers:
                page_answers[q_num] = session['survey_answers'].get(str(q_num))
            
            unanswered = []
            for q_num, ans in page_answers.items():
                if not ans:
                    unanswered.append(q_num)
            
            if unanswered:
                db.close()
                return render_template("questionnaire.html",
                                     current_questions=current_questions,
                                     saved_answers=session['survey_answers'],
                                     page=page,
                                     total_pages=total_pages,
                                     start_index=start_index,
                                     end_index=end_index,
                                     total_questions=total_questions,
                                     error="Пожалуйста, ответьте на все вопросы на этой странице. Не отвечены вопросы: %s" % ', '.join(map(str, unanswered)))
            
            db.close()
            return redirect(url_for('questionnaire', page=page + 1))
        
        elif action == 'prev':
            db.close()
            return redirect(url_for('questionnaire', page=page - 1))
        
        elif action == 'submit':
            if len(session['survey_answers']) < total_questions:
                db.close()
                return render_template("questionnaire.html",
                                     current_questions=current_questions,
                                     saved_answers=session['survey_answers'],
                                     page=page,
                                     total_pages=total_pages,
                                     start_index=start_index,
                                     end_index=end_index,
                                     total_questions=total_questions,
                                     error="Вы ответили только на %s из %s вопросов. Пожалуйста, вернитесь и ответьте на все вопросы." % (len(session['survey_answers']), total_questions))
            
            try:
                user_data = session['user_data']
                
                # Получаем или создаем group_id
                group_id = None
                if user_data.get('group_name'):
                    group_query = "SELECT id FROM student_groups WHERE group_name = %s"
                    group_result = db.execute_query(group_query, (user_data['group_name'],))
                    if group_result:
                        group_id = group_result[0][0]
                    else:
                        insert_group = "INSERT INTO student_groups (group_name) VALUES (%s) RETURNING id"
                        group_result = db.execute_query(insert_group, (user_data['group_name'],))
                        if group_result:
                            group_id = group_result[0][0]
                
                # Сохраняем студента вместе с group_id (group_id теперь в students)
                student_query = """
                    INSERT INTO students (last_name, first_name, middle_name, birth_date, gender, group_id)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id
                """
                student_result = db.execute_query(student_query, 
                    (user_data['last_name'], user_data['first_name'], 
                     user_data.get('middle_name') or None, 
                     user_data['birth_date'], user_data['gender'],
                     group_id))
                
                if not student_result:
                    db.close()
                    return render_template("questionnaire.html",
                                         current_questions=current_questions,
                                         saved_answers=session['survey_answers'],
                                         page=page,
                                         total_pages=total_pages,
                                         start_index=start_index,
                                         end_index=end_index,
                                         total_questions=total_questions,
                                         error="Ошибка при сохранении данных студента")
                
                student_id = student_result[0][0]
                
                # Создаем опрос (без group_id, так как его больше нет в surveys)
                survey_query = """
                    INSERT INTO surveys (student_id, survey_date)
                    VALUES (%s, %s)
                    RETURNING id
                """
                survey_result = db.execute_query(survey_query, 
                    (student_id, date.today()))
                
                if not survey_result:
                    db.close()
                    return render_template("questionnaire.html",
                                         current_questions=current_questions,
                                         saved_answers=session['survey_answers'],
                                         page=page,
                                         total_pages=total_pages,
                                         start_index=start_index,
                                         end_index=end_index,
                                         total_questions=total_questions,
                                         error="Ошибка при создании опроса")
                
                survey_id = survey_result[0][0]
                
                for question_num_str, answer in session['survey_answers'].items():
                    question_num = int(question_num_str)
                    question_id_query = "SELECT id FROM questions WHERE question_number = %s"
                    q_result = db.execute_query(question_id_query, (question_num,))
                    
                    if q_result:
                        question_id = q_result[0][0]
                        answer_query = """
                            INSERT INTO survey_answers (survey_id, question_id, answer)
                            VALUES (%s, %s, %s)
                        """
                        db.execute_insert(answer_query, (survey_id, question_id, answer))
                
                db.conn.commit()
                db.close()
                
                session.pop('survey_answers', None)
                session.pop('user_data', None)
                
                return redirect(url_for('thank_you'))
                
            except Exception as e:
                db.conn.rollback()
                db.close()
                return render_template("questionnaire.html",
                                     current_questions=current_questions,
                                     saved_answers=session['survey_answers'],
                                     page=page,
                                     total_pages=total_pages,
                                     start_index=start_index,
                                     end_index=end_index,
                                     total_questions=total_questions,
                                     error="Ошибка при сохранении данных: %s" % str(e))
    
    db.close()
    return render_template("questionnaire.html",
                         current_questions=current_questions,
                         saved_answers=session.get('survey_answers', {}),
                         page=page,
                         total_pages=total_pages,
                         start_index=start_index,
                         end_index=end_index,
                         total_questions=total_questions)


@app.route("/thank-you")
def thank_you():
    """Страница благодарности"""
    if session.get('role') == 'admin':
        session.clear()
        return redirect(url_for('index'))
    return render_template("thank_you.html")


# ========== Административные маршруты ==========

@app.route("/admin")
def admin_panel():
    """Панель администратора"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    full_name = request.args.get('full_name', '')
    group_filter = request.args.get('group', '')
    gender_filter = request.args.get('gender', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    birth_year = request.args.get('birth_year', '')
    sort_by = request.args.get('sort_by', 'survey_date')
    sort_order = request.args.get('sort_order', 'desc')
    
    if db.connect():
        # Исправленный запрос: group_id теперь в students, а не в surveys
        query = """
            SELECT 
                s.id as survey_id,
                s.survey_date,
                st.last_name,
                st.first_name,
                st.middle_name,
                st.birth_date,
                st.gender,
                sg.group_name,
                COUNT(sa.id) as answers_count,
                EXTRACT(YEAR FROM st.birth_date) as birth_year
            FROM surveys s
            JOIN students st ON s.student_id = st.id
            LEFT JOIN student_groups sg ON st.group_id = sg.id
            LEFT JOIN survey_answers sa ON s.id = sa.survey_id
            WHERE 1=1
        """
        params = []
        
        if full_name:
            query += """ AND (st.last_name ILIKE %s 
                           OR st.first_name ILIKE %s 
                           OR st.middle_name ILIKE %s
                           OR CONCAT(st.last_name, ' ', st.first_name, ' ', COALESCE(st.middle_name, '')) ILIKE %s)"""
            search_pattern = f'%{full_name}%'
            params.extend([search_pattern, search_pattern, search_pattern, search_pattern])
        
        if group_filter:
            query += " AND sg.group_name = %s"
            params.append(group_filter)
        
        if gender_filter:
            query += " AND st.gender = %s"
            params.append(gender_filter)
        
        if date_from:
            query += " AND s.survey_date >= %s"
            params.append(date_from)
        
        if date_to:
            query += " AND s.survey_date <= %s"
            params.append(date_to)
        
        if birth_year:
            query += " AND EXTRACT(YEAR FROM st.birth_date) = %s"
            params.append(birth_year)
        
        query += " GROUP BY s.id, st.id, sg.id"
        
        valid_sort_fields = {
            'id': 's.id',
            'full_name': 'st.last_name',
            'birth_date': 'st.birth_date',
            'birth_year': 'EXTRACT(YEAR FROM st.birth_date)',
            'gender': 'st.gender',
            'group_name': 'sg.group_name',
            'survey_date': 's.survey_date',
            'answers_count': 'COUNT(sa.id)'
        }
        
        sort_field = valid_sort_fields.get(sort_by, 's.survey_date')
        sort_direction = 'ASC' if sort_order == 'asc' else 'DESC'
        query += f" ORDER BY {sort_field} {sort_direction}"
        
        surveys_raw = db.execute_query(query, tuple(params) if params else None)
        
        surveys = []
        if surveys_raw:
            for row in surveys_raw:
                surveys.append({
                    'id': row[0],
                    'survey_date': row[1],
                    'last_name': row[2],
                    'first_name': row[3],
                    'middle_name': row[4],
                    'birth_date': row[5],
                    'gender': row[6],
                    'group_name': row[7],
                    'answers_count': row[8],
                    'birth_year': int(row[9]) if row[9] else None
                })
        
        groups, birth_years = get_filter_options(db)
        db.close()
        
        return render_template("admin.html", 
                             surveys=surveys, 
                             groups=groups,
                             birth_years=birth_years,
                             current_full_name=full_name,
                             current_group=group_filter,
                             current_gender=gender_filter,
                             current_date_from=date_from,
                             current_date_to=date_to,
                             current_birth_year=birth_year,
                             current_sort_by=sort_by,
                             current_sort_order=sort_order)
    
    return render_template("admin.html", surveys=[], groups=[], birth_years=[])


@app.route("/admin/generate_group_protocol")
def generate_group_protocol():
    """Формирование протокола для всей группы"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    group_name = request.args.get('group', '')
    
    if db.connect():
        if group_name:
            # Исправлено: group_id теперь в students, а не в surveys
            query = """
                SELECT 
                    s.id as survey_id,
                    st.last_name,
                    st.first_name,
                    st.middle_name,
                    st.birth_date
                FROM surveys s
                JOIN students st ON s.student_id = st.id
                LEFT JOIN student_groups sg ON st.group_id = sg.id
                WHERE sg.group_name = %s
                ORDER BY st.last_name, st.first_name
            """
            surveys_data = db.execute_query(query, (group_name,))
        else:
            query = """
                SELECT 
                    s.id as survey_id,
                    st.last_name,
                    st.first_name,
                    st.middle_name,
                    st.birth_date
                FROM surveys s
                JOIN students st ON s.student_id = st.id
                ORDER BY st.last_name, st.first_name
            """
            surveys_data = db.execute_query(query)
        
        if not surveys_data:
            db.close()
            flash(f"Нет данных для формирования протокола", "error")
            return redirect(url_for('admin_panel'))
        
        db.close()
        
        doc = generate_group_protocol_doc(group_name, surveys_data)
        
        file_stream = BytesIO()
        doc.save(file_stream)
        file_stream.seek(0)
        
        filename = f"Протокол_{group_name if group_name else 'Все_опросы'}_{datetime.now().strftime('%Y%m%d_%H%M')}.docx"
        return send_file(file_stream, download_name=filename, as_attachment=True)
    
    return "Ошибка подключения к БД", 500


@app.route("/admin/generate_answer_sheet/<int:survey_id>")
def generate_answer_sheet(survey_id):
    """Формирование бланка ответов для конкретного студента"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    if db.connect():
        # Исправлено: group_id теперь в students, а не в surveys
        survey_query = """
            SELECT 
                s.id,
                s.survey_date,
                st.last_name,
                st.first_name,
                st.middle_name,
                st.birth_date,
                st.gender,
                sg.group_name
            FROM surveys s
            JOIN students st ON s.student_id = st.id
            LEFT JOIN student_groups sg ON st.group_id = sg.id
            WHERE s.id = %s
        """
        survey_info = db.execute_query(survey_query, (survey_id,))
        
        if not survey_info:
            db.close()
            flash(f"Опрос не найден", "error")
            return redirect(url_for('admin_panel'))
        
        survey = survey_info[0]
        
        answers_query = """
            SELECT 
                q.question_number,
                sa.answer
            FROM survey_answers sa
            JOIN questions q ON sa.question_id = q.id
            WHERE sa.survey_id = %s
            ORDER BY q.question_number
        """
        answers_raw = db.execute_query(answers_query, (survey_id,))
        
        answers = {}
        for ans in answers_raw:
            answers[ans[0]] = ans[1]
        
        db.close()
        
        doc = generate_answer_sheet_doc(survey, answers)
        
        file_stream = BytesIO()
        doc.save(file_stream)
        file_stream.seek(0)
        
        filename = f"Бланк_ответов_{survey[2]}_{survey[3]}.docx"
        return send_file(file_stream, download_name=filename, as_attachment=True)
    
    return "Ошибка подключения к БД", 500


@app.route("/admin/export_with_chart")
def export_with_chart():
    """Экспорт результатов опросов в Excel-файл с таблицей и круговой диаграммой"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    filters = {
        'full_name': request.args.get('full_name', ''),
        'group': request.args.get('group', ''),
        'gender': request.args.get('gender', ''),
        'date_from': request.args.get('date_from', ''),
        'date_to': request.args.get('date_to', ''),
        'birth_year': request.args.get('birth_year', '')
    }
    
    if not db.connect():
        flash("Ошибка подключения к базе данных", "error")
        return redirect(url_for('admin_panel'))
    
    try:
        excel_file, error = export_with_chart_data(db, filters)
        
        if error:
            flash(error, "error")
            return redirect(url_for('admin_panel'))
        
        db.close()
        
        filename = f"Результаты_опросов_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        
        excel_file.seek(0)
        return send_file(
            excel_file,
            download_name=filename,
            as_attachment=True,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
    except Exception as e:
        db.close()
        flash(f"Ошибка при экспорте: {str(e)}", "error")
        return redirect(url_for('admin_panel'))


@app.route("/admin/stats")
def admin_stats():
    """Статистика по опросам (в формате JSON)"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    if db.connect():
        filters = {
            'group': request.args.get('group', ''),
            'gender': request.args.get('gender', ''),
            'date_from': request.args.get('date_from', ''),
            'date_to': request.args.get('date_to', ''),
            'birth_year': request.args.get('birth_year', '')
        }
        
        stats = get_overall_statistics(db, filters)
        groups_stats = get_groups_statistics(db, filters)
        date_stats = get_date_statistics(db, 30, filters)
        
        db.close()
        
        return jsonify({
            'total_surveys': stats['total_surveys'],
            'groups_stats': groups_stats,
            'date_stats': date_stats,
            'criteria_averages': stats['criteria_averages']
        })
    
    return jsonify({'error': 'Ошибка подключения к базе данных'}), 500


@app.route("/admin/stats/charts")
def admin_stats_charts():
    """Страница со статистикой в виде диаграмм"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    group_filter = request.args.get('group', '')
    gender_filter = request.args.get('gender', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    birth_year = request.args.get('birth_year', '')
    
    if db.connect():
        groups, birth_years = get_filter_options(db)
        db.close()
        
        return render_template("admin_stats_charts.html",
                             groups=groups,
                             birth_years=birth_years,
                             current_group=group_filter,
                             current_gender=gender_filter,
                             current_date_from=date_from,
                             current_date_to=date_to,
                             current_birth_year=birth_year)
    
    return render_template("admin_stats_charts.html", groups=[], birth_years=[])


@app.route("/admin/api/stats/charts")
def admin_api_stats_charts():
    """API для получения статистики для диаграмм"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    filters = {
        'group': request.args.get('group', ''),
        'gender': request.args.get('gender', ''),
        'date_from': request.args.get('date_from', ''),
        'date_to': request.args.get('date_to', ''),
        'birth_year': request.args.get('birth_year', '')
    }
    
    if db.connect():
        stats = get_charts_statistics(db, filters)
        db.close()
        return jsonify(stats)
    
    return jsonify({'error': 'Ошибка подключения к БД'}), 500


# ========== Маршруты для управления вопросами ==========

@app.route("/admin/questions")
def admin_questions():
    """Управление вопросами"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    if db.connect():
        questions = get_all_questions(db)
        categories = get_categories_list(db)
        db.close()
        return render_template("admin_questions.html", 
                             questions=questions, 
                             categories=categories)
    
    return render_template("admin_questions.html", questions=[], categories=[])


@app.route("/admin/questions/add", methods=["GET", "POST"])
def admin_add_question():
    """Добавление нового вопроса"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    if db.connect():
        if request.method == "POST":
            category_id = request.form.get('category_id')
            question_text = request.form.get('question_text')
            
            error = None
            if not category_id or not question_text:
                error = "Все поля обязательны для заполнения"
            else:
                try:
                    next_number_query = "SELECT COALESCE(MAX(question_number), 0) + 1 FROM questions"
                    next_number_result = db.execute_query(next_number_query)
                    next_number = next_number_result[0][0] if next_number_result else 1
                    
                    success, message = add_question(db, next_number, int(category_id), question_text)
                    if success:
                        db.close()
                        flash(message, "success")
                        return redirect(url_for('admin_questions'))
                    else:
                        error = message
                except ValueError:
                    error = "Некорректные данные"
            
            categories = get_categories_list(db)
            db.close()
            return render_template("admin_question_form.html", 
                                 categories=categories, 
                                 error=error,
                                 title="Добавление вопроса")
        
        categories = get_categories_list(db)
        db.close()
        return render_template("admin_question_form.html", 
                             categories=categories, 
                             title="Добавление вопроса")
    
    flash("Ошибка подключения к базе данных", "error")
    return redirect(url_for('admin_questions'))


@app.route("/admin/questions/edit/<int:question_id>", methods=["GET", "POST"])
def admin_edit_question(question_id):
    """Редактирование вопроса"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    if db.connect():
        if request.method == "POST":
            category_id = request.form.get('category_id')
            question_text = request.form.get('question_text')
            
            error = None
            if not category_id or not question_text:
                error = "Все поля обязательны для заполнения"
            else:
                current_question = get_question_by_id(db, question_id)
                if not current_question:
                    error = "Вопрос не найден"
                else:
                    question_number = current_question[1]
                    success, message = update_question(db, question_id, question_number, int(category_id), question_text)
                    if success:
                        db.close()
                        flash(message, "success")
                        return redirect(url_for('admin_questions'))
                    else:
                        error = message
            
            question = get_question_by_id(db, question_id)
            categories = get_categories_list(db)
            db.close()
            return render_template("admin_question_form.html", 
                                 question=question,
                                 categories=categories, 
                                 error=error,
                                 title="Редактирование вопроса")
        
        question = get_question_by_id(db, question_id)
        
        if not question:
            db.close()
            flash("Вопрос не найден", "error")
            return redirect(url_for('admin_questions'))
        
        categories = get_categories_list(db)
        db.close()
        
        return render_template("admin_question_form.html", 
                             question=question,
                             categories=categories, 
                             title="Редактирование вопроса")
    
    flash("Ошибка подключения к базе данных", "error")
    return redirect(url_for('admin_questions'))


@app.route("/admin/questions/delete/<int:question_id>", methods=["POST"])
def admin_delete_question(question_id):
    """Удаление вопроса"""
    if not session.get('role') == 'admin':
        flash("Недостаточно прав", "error")
        return redirect(url_for('admin_questions'))
    
    if db.connect():
        success, message = delete_question(db, question_id)
        db.close()
        
        if success:
            if db.connect():
                reorder_question_numbers(db)
                db.close()
            flash(message, "success")
        else:
            flash(message, "error")
        
        return redirect(url_for('admin_questions'))
    
    flash("Ошибка подключения к базе данных", "error")
    return redirect(url_for('admin_questions'))


# ========== Маршруты для управления категориями ==========

@app.route("/admin/categories")
def admin_categories():
    """Управление категориями вопросов"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    if db.connect():
        categories = get_all_categories(db)
        db.close()
        return render_template("admin_categories.html", categories=categories)
    
    return render_template("admin_categories.html", categories=[])


@app.route("/admin/categories/add", methods=["GET", "POST"])
def admin_add_category():
    """Добавление новой категории"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    if db.connect():
        if request.method == "POST":
            category_name = request.form.get('category_name', '').strip()
            success, message = add_category(db, category_name)
            db.close()
            
            if success:
                flash(message, "success")
                return redirect(url_for('admin_categories'))
            else:
                return render_template("admin_category_form.html", 
                                     error=message,
                                     title="Добавление категории")
        
        db.close()
        return render_template("admin_category_form.html", title="Добавление категории")
    
    flash("Ошибка подключения к базе данных", "error")
    return redirect(url_for('admin_categories'))


@app.route("/admin/categories/edit/<int:category_id>", methods=["GET", "POST"])
def admin_edit_category(category_id):
    """Редактирование существующей категории"""
    if not session.get('role') == 'admin':
        return redirect(url_for('index'))
    
    if db.connect():
        if request.method == "POST":
            category_name = request.form.get('category_name', '').strip()
            success, message = update_category(db, category_id, category_name)
            db.close()
            
            if success:
                flash(message, "success")
                return redirect(url_for('admin_categories'))
            else:
                category = get_category_by_id(db, category_id)
                return render_template("admin_category_form.html", 
                                     category=category,
                                     error=message,
                                     title="Редактирование категории")
        
        category = get_category_by_id(db, category_id)
        
        if not category:
            db.close()
            flash("Категория не найдена", "error")
            return redirect(url_for('admin_categories'))
        
        db.close()
        return render_template("admin_category_form.html", 
                             category=category,
                             title="Редактирование категории")
    
    flash("Ошибка подключения к базе данных", "error")
    return redirect(url_for('admin_categories'))


@app.route("/admin/categories/delete/<int:category_id>", methods=["POST"])
def admin_delete_category(category_id):
    """Удаление категории"""
    if not session.get('role') == 'admin':
        flash("Недостаточно прав", "error")
        return redirect(url_for('admin_categories'))
    
    if db.connect():
        success, message = delete_category(db, category_id)
        db.close()
        
        if success:
            flash(message, "success")
        else:
            flash(message, "error")
        
        return redirect(url_for('admin_categories'))
    
    flash("Ошибка подключения к базе данных", "error")
    return redirect(url_for('admin_categories'))


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=False, host='0.0.0.0', port=port)