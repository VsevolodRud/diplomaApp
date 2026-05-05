from collections import defaultdict
from documents import calculate_criteria_scores

def get_surveys_with_filters(db, filters=None):
    """ Получение опросов с применением фильтров """
    if filters is None:
        filters = {}
    
    group_filter = filters.get('group', '')
    gender_filter = filters.get('gender', '')
    date_from = filters.get('date_from', '')
    date_to = filters.get('date_to', '')
    birth_year = filters.get('birth_year', '')
    
    # ИСПРАВЛЕНО: group_id теперь в students, а не в surveys
    survey_query = """
        SELECT DISTINCT s.id, s.student_id, s.survey_date, st.last_name, 
               st.first_name, st.middle_name, st.birth_date, st.gender, sg.group_name
        FROM surveys s
        JOIN students st ON s.student_id = st.id
        LEFT JOIN student_groups sg ON st.group_id = sg.id
        WHERE 1=1
    """
    params = []
    
    if group_filter:
        survey_query += " AND sg.group_name = %s"
        params.append(group_filter)
    
    if gender_filter:
        survey_query += " AND st.gender = %s"
        params.append(gender_filter)
    
    if date_from:
        survey_query += " AND s.survey_date >= %s"
        params.append(date_from)
    
    if date_to:
        survey_query += " AND s.survey_date <= %s"
        params.append(date_to)
    
    if birth_year:
        survey_query += " AND EXTRACT(YEAR FROM st.birth_date) = %s"
        params.append(birth_year)
    
    survey_query += " ORDER BY s.survey_date DESC"
    
    surveys_data = db.execute_query(survey_query, tuple(params) if params else None)
    
    if not surveys_data:
        return [], [], []
    
    survey_ids = [s[0] for s in surveys_data]
    student_ids = list(set([s[1] for s in surveys_data]))
    
    return survey_ids, student_ids, surveys_data


def get_charts_statistics(db, filters=None):
    """ Получение статистики для диаграмм с учетом фильтров """
    survey_ids, student_ids, surveys_data = get_surveys_with_filters(db, filters)
    
    if not survey_ids:
        return {
            'criteria_names': [],
            'total_scores': [],
            'average_scores': [],
            'max_possible_scores': [],
            'total_surveys': 0,
            'total_students': 0,
            'overall_average': 0,
            'surveys_data': []
        }
    
    # Получаем все категории
    categories_query = "SELECT id, name FROM question_categories ORDER BY id"
    categories = db.execute_query(categories_query)
    categories_dict = {cat[0]: cat[1] for cat in categories} if categories else {}
    
    # Получаем максимально возможные баллы по каждому критерию
    max_scores_query = """
        SELECT qc.id, COUNT(q.id) as max_score
        FROM questions q
        JOIN question_categories qc ON q.category_id = qc.id
        GROUP BY qc.id
        ORDER BY qc.id
    """
    max_scores = db.execute_query(max_scores_query)
    max_scores_dict = {ms[0]: ms[1] for ms in max_scores} if max_scores else {}
    
    # Собираем баллы по критериям для каждого опроса
    criteria_totals = defaultdict(int)
    criteria_counts = defaultdict(int)
    all_scores = []  # для расчета общего среднего
    
    for survey_id in survey_ids:
        scores = calculate_criteria_scores(survey_id)
        if scores:
            all_scores.append(scores)
            for criteria_id, score in scores.items():
                criteria_totals[criteria_id] += score
                criteria_counts[criteria_id] += 1
    
    # Формируем данные для ответа
    criteria_names = []
    total_scores = []
    average_scores = []
    max_possible_scores = []
    
    for criteria_id in sorted(categories_dict.keys()):
        criteria_names.append(categories_dict[criteria_id])
        total_scores.append(criteria_totals.get(criteria_id, 0))
        
        avg = 0
        if criteria_counts.get(criteria_id, 0) > 0:
            avg = criteria_totals.get(criteria_id, 0) / criteria_counts.get(criteria_id, 1)
        average_scores.append(avg)
        max_possible_scores.append(max_scores_dict.get(criteria_id, 0))
    
    # Вычисляем общий средний балл
    overall_avg = 0
    if all_scores:
        all_values = [score for scores_dict in all_scores for score in scores_dict.values()]
        overall_avg = sum(all_values) / len(all_values) if all_values else 0
    
    return {
        'criteria_names': criteria_names,
        'total_scores': total_scores,
        'average_scores': average_scores,
        'max_possible_scores': max_possible_scores,
        'total_surveys': len(survey_ids),
        'total_students': len(student_ids),
        'overall_average': overall_avg,
        'surveys_data': surveys_data
    }


def get_groups_statistics(db, filters=None):
    """ Получение статистики по группам """
    if filters is None:
        filters = {}
    
    group_filter = filters.get('group', '')
    gender_filter = filters.get('gender', '')
    date_from = filters.get('date_from', '')
    date_to = filters.get('date_to', '')
    birth_year = filters.get('birth_year', '')
    
    # ИСПРАВЛЕНО: group_id теперь в students, а не в surveys
    query = """
        SELECT sg.group_name, COUNT(DISTINCT s.id) as survey_count, 
               COUNT(DISTINCT s.student_id) as student_count
        FROM surveys s
        JOIN students st ON s.student_id = st.id
        LEFT JOIN student_groups sg ON st.group_id = sg.id
        WHERE 1=1
    """
    params = []
    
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
    
    query += " GROUP BY sg.group_name ORDER BY survey_count DESC"
    
    groups_stats = db.execute_query(query, tuple(params) if params else None)
    
    if not groups_stats:
        return []
    
    return [{'name': g[0] or 'Без группы', 'survey_count': g[1], 'student_count': g[2]} 
            for g in groups_stats]


def get_date_statistics(db, days=30, filters=None):
    """ Получение статистики по датам """
    if filters is None:
        filters = {}
    
    group_filter = filters.get('group', '')
    gender_filter = filters.get('gender', '')
    birth_year = filters.get('birth_year', '')
    date_from_filter = filters.get('date_from', '')
    date_to_filter = filters.get('date_to', '')
    
    # ИСПРАВЛЕНО: group_id теперь в students, а не в surveys
    query = """
        SELECT s.survey_date, COUNT(DISTINCT s.id) as count
        FROM surveys s
        JOIN students st ON s.student_id = st.id
        LEFT JOIN student_groups sg ON st.group_id = sg.id
        WHERE s.survey_date >= CURRENT_DATE - INTERVAL '%s days'
    """ % days
    
    params = []
    
    if group_filter:
        query += " AND sg.group_name = %s"
        params.append(group_filter)
    
    if gender_filter:
        query += " AND st.gender = %s"
        params.append(gender_filter)
    
    if birth_year:
        query += " AND EXTRACT(YEAR FROM st.birth_date) = %s"
        params.append(birth_year)
    
    if date_from_filter:
        query += " AND s.survey_date >= %s"
        params.append(date_from_filter)
    
    if date_to_filter:
        query += " AND s.survey_date <= %s"
        params.append(date_to_filter)
    
    query += " GROUP BY s.survey_date ORDER BY s.survey_date"
    
    date_stats = db.execute_query(query, tuple(params) if params else None)
    
    if not date_stats:
        return []
    
    return [{'date': d[0].strftime('%Y-%m-%d'), 'count': d[1]} for d in date_stats]


def get_criteria_averages_for_surveys(db, survey_ids):
    """ Получение средних баллов по критериям для списка опросов """
    if not survey_ids:
        return {}
    
    criteria_totals = defaultdict(int)
    criteria_counts = defaultdict(int)
    
    for survey_id in survey_ids:
        scores = calculate_criteria_scores(survey_id)
        if scores:
            for criteria_id, score in scores.items():
                criteria_totals[criteria_id] += score
                criteria_counts[criteria_id] += 1
    
    criteria_averages = {}
    for criteria_id in criteria_totals:
        if criteria_counts[criteria_id] > 0:
            criteria_averages[criteria_id] = criteria_totals[criteria_id] / criteria_counts[criteria_id]
        else:
            criteria_averages[criteria_id] = 0
    
    return criteria_averages


def get_overall_statistics(db, filters=None):
    """ Получение общей статистики """
    if filters is None:
        filters = {}
    
    group_filter = filters.get('group', '')
    gender_filter = filters.get('gender', '')
    date_from = filters.get('date_from', '')
    date_to = filters.get('date_to', '')
    birth_year = filters.get('birth_year', '')
    
    # Общее количество опросов
    total_query = "SELECT COUNT(*) FROM surveys s"
    total_params = []
    
    if any([group_filter, gender_filter, date_from, date_to, birth_year]):
        total_query += """
            JOIN students st ON s.student_id = st.id
            LEFT JOIN student_groups sg ON st.group_id = sg.id
            WHERE 1=1
        """
        
        if group_filter:
            total_query += " AND sg.group_name = %s"
            total_params.append(group_filter)
        
        if gender_filter:
            total_query += " AND st.gender = %s"
            total_params.append(gender_filter)
        
        if date_from:
            total_query += " AND s.survey_date >= %s"
            total_params.append(date_from)
        
        if date_to:
            total_query += " AND s.survey_date <= %s"
            total_params.append(date_to)
        
        if birth_year:
            total_query += " AND EXTRACT(YEAR FROM st.birth_date) = %s"
            total_params.append(birth_year)
    
    total = db.execute_query(total_query, tuple(total_params) if total_params else None)
    total_count = total[0][0] if total else 0
    
    # Общее количество уникальных студентов
    students_query = "SELECT COUNT(DISTINCT student_id) FROM surveys s"
    students_params = []
    
    if any([group_filter, gender_filter, date_from, date_to, birth_year]):
        students_query += """
            JOIN students st ON s.student_id = st.id
            LEFT JOIN student_groups sg ON st.group_id = sg.id
            WHERE 1=1
        """
        
        if group_filter:
            students_query += " AND sg.group_name = %s"
            students_params.append(group_filter)
        
        if gender_filter:
            students_query += " AND st.gender = %s"
            students_params.append(gender_filter)
        
        if date_from:
            students_query += " AND s.survey_date >= %s"
            students_params.append(date_from)
        
        if date_to:
            students_query += " AND s.survey_date <= %s"
            students_params.append(date_to)
        
        if birth_year:
            students_query += " AND EXTRACT(YEAR FROM st.birth_date) = %s"
            students_params.append(birth_year)
    
    students_result = db.execute_query(students_query, tuple(students_params) if students_params else None)
    students_count = students_result[0][0] if students_result else 0
    
    # Получаем все опросы для расчета средних баллов
    survey_ids, _, _ = get_surveys_with_filters(db, filters)
    criteria_averages = get_criteria_averages_for_surveys(db, survey_ids)
    
    return {
        'total_surveys': total_count,
        'total_students': students_count,
        'criteria_averages': criteria_averages
    }


def get_filter_options(db):
    """ Получение доступных опций для фильтров """
    # Список групп
    groups_raw = db.execute_query("SELECT group_name FROM student_groups ORDER BY group_name")
    groups = [g[0] for g in groups_raw] if groups_raw else []
    
    # Список годов рождения
    years_raw = db.execute_query("""
        SELECT DISTINCT EXTRACT(YEAR FROM birth_date) as birth_year 
        FROM students 
        WHERE birth_date IS NOT NULL 
        ORDER BY birth_year DESC
    """)
    birth_years = [int(y[0]) for y in years_raw] if years_raw else []
    
    return groups, birth_years