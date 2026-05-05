import pandas as pd
from io import BytesIO
from openpyxl.styles import Font, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.chart import PieChart, Reference
from documents import calculate_criteria_scores

def export_with_chart_data(db, filters):
    """ Экспорт результатов опросов в Excel с круговой диаграммой """
    # 1. Получаем все вопросы
    questions_query = """
        SELECT q.id, q.question_number, q.question_text, qc.name as category_name
        FROM questions q
        JOIN question_categories qc ON q.category_id = qc.id
        ORDER BY q.question_number
    """
    all_questions = db.execute_query(questions_query)
    
    if not all_questions:
        return None, "Нет вопросов в опроснике"
    
    question_numbers = sorted([q[1] for q in all_questions])
    
    # 2. Формируем запрос для получения опросов с фильтрами
    surveys_query = """
        SELECT DISTINCT
            s.id as survey_id,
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
        WHERE 1=1
    """
    params = []
    
    if filters.get('full_name'):
        surveys_query += """ AND (st.last_name ILIKE %s 
                               OR st.first_name ILIKE %s 
                               OR st.middle_name ILIKE %s
                               OR CONCAT(st.last_name, ' ', st.first_name, ' ', COALESCE(st.middle_name, '')) ILIKE %s)"""
        search_pattern = f'%{filters["full_name"]}%'
        params.extend([search_pattern, search_pattern, search_pattern, search_pattern])
    
    if filters.get('group'):
        surveys_query += " AND sg.group_name = %s"
        params.append(filters['group'])
    
    if filters.get('gender'):
        surveys_query += " AND st.gender = %s"
        params.append(filters['gender'])
    
    if filters.get('date_from'):
        surveys_query += " AND s.survey_date >= %s"
        params.append(filters['date_from'])
    
    if filters.get('date_to'):
        surveys_query += " AND s.survey_date <= %s"
        params.append(filters['date_to'])
    
    if filters.get('birth_year'):
        surveys_query += " AND EXTRACT(YEAR FROM st.birth_date) = %s"
        params.append(filters['birth_year'])
    
    surveys_query += " ORDER BY s.survey_date DESC"
    
    all_surveys = db.execute_query(surveys_query, tuple(params) if params else None)
    
    if not all_surveys:
        return None, "Нет данных для экспорта"
    
    # 3. Формируем данные для таблицы
    results_data = []
    criteria_scores_list = []
    
    for survey in all_surveys:
        survey_id = survey[0]
        survey_date = survey[1]
        last_name = survey[2]
        first_name = survey[3]
        middle_name = survey[4] or ''
        birth_date = survey[5]
        gender = survey[6]
        group_name = survey[7] or 'Не указана'
        
        answers_query = """
            SELECT q.question_number, sa.answer
            FROM survey_answers sa
            JOIN questions q ON sa.question_id = q.id
            WHERE sa.survey_id = %s
        """
        answers = db.execute_query(answers_query, (survey_id,))
        answers_dict = {a[0]: a[1] for a in answers}
        
        row = {
            'Дата опроса': survey_date,
            'Группа': group_name,
            'Фамилия': last_name,
            'Имя': first_name,
            'Отчество': middle_name,
            'Дата рождения': birth_date,
            'Пол': gender
        }
        
        for q_num in question_numbers:
            answer = answers_dict.get(q_num, '')
            row[str(q_num)] = answer
        
        results_data.append(row)
        
        scores = calculate_criteria_scores(survey_id)
        if scores:
            criteria_scores_list.append(scores)
    
    # 4. Создаем DataFrame с результатами
    df_results = pd.DataFrame(results_data)
    
    # 5. Создаем DataFrame со списком вопросов
    questions_data = []
    for q in all_questions:
        questions_data.append({
            '№ вопроса': q[1],
            'Текст вопроса': q[2],
            'Категория': q[3]
        })
    
    # 6. Создаем Excel файл
    output = BytesIO()
    
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        # Лист 1: Результаты опросов
        df_results.to_excel(writer, sheet_name='Результаты опросов', index=False)
        
        workbook = writer.book
        worksheet = writer.sheets['Результаты опросов']
        
        # Форматирование
        header_font = Font(bold=True)
        for col_idx in range(1, len(df_results.columns) + 1):
            cell = worksheet.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center', vertical='center')
        
        # Добавляем список вопросов
        start_row_questions = len(df_results) + 4
        
        header_cell = worksheet.cell(row=start_row_questions, column=1, value="СПИСОК ВОПРОСОВ")
        header_cell.font = Font(bold=True, size=12)
        
        worksheet.cell(row=start_row_questions + 1, column=1, value="№ вопроса")
        worksheet.cell(row=start_row_questions + 1, column=2, value="Текст вопроса")
        worksheet.cell(row=start_row_questions + 1, column=3, value="Категория")
        
        for col_idx in range(1, 4):
            cell = worksheet.cell(row=start_row_questions + 1, column=col_idx)
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal='center', vertical='center')
        
        for i, row_data in enumerate(questions_data, start=start_row_questions + 2):
            worksheet.cell(row=i, column=1, value=row_data['№ вопроса'])
            worksheet.cell(row=i, column=2, value=row_data['Текст вопроса'])
            worksheet.cell(row=i, column=3, value=row_data['Категория'])
        
        # Настройка ширины столбцов
        for col_idx in range(1, len(df_results.columns) + 1):
            max_length = 0
            for row_idx in range(1, len(df_results) + 2):
                cell = worksheet.cell(row=row_idx, column=col_idx)
                try:
                    if cell.value and len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 25)
            worksheet.column_dimensions[get_column_letter(col_idx)].width = adjusted_width
        
        # Создаем второй лист для диаграммы
        chart_sheet = workbook.create_sheet('Статистика по критериям')
        
        # Получаем все категории
        categories_query = "SELECT id, name FROM question_categories ORDER BY id"
        categories = db.execute_query(categories_query)
        
        # Получаем максимальные баллы
        max_scores_query = """
            SELECT qc.id, COUNT(q.id) as max_score
            FROM questions q
            JOIN question_categories qc ON q.category_id = qc.id
            GROUP BY qc.id
            ORDER BY qc.id
        """
        max_scores = db.execute_query(max_scores_query)
        max_scores_dict = {ms[0]: ms[1] for ms in max_scores} if max_scores else {}
        
        # Рассчитываем суммарные баллы
        criteria_totals = {}
        criteria_names = {}
        
        for cat_id, cat_name in categories:
            criteria_names[cat_id] = cat_name
            criteria_totals[cat_id] = 0
        
        for scores in criteria_scores_list:
            for criteria_id, score in scores.items():
                if criteria_id in criteria_totals:
                    criteria_totals[criteria_id] += score
        
        # Подготавливаем данные для диаграммы
        chart_data_rows = []
        for cat_id, cat_name in criteria_names.items():
            total = criteria_totals.get(cat_id, 0)
            if total > 0:
                chart_data_rows.append({
                    'criteria': cat_name,
                    'total': total
                })
        
        if chart_data_rows:
            # Записываем данные
            chart_sheet.cell(row=1, column=1, value="Критерий")
            chart_sheet.cell(row=1, column=2, value="Сумма баллов")
            
            for col_idx in range(1, 5):
                cell = chart_sheet.cell(row=1, column=col_idx)
                cell.font = Font(bold=True)
                cell.alignment = Alignment(horizontal='center', vertical='center')
            
            for i, row_data in enumerate(chart_data_rows, start=2):
                chart_sheet.cell(row=i, column=1, value=row_data['criteria'])
                chart_sheet.cell(row=i, column=2, value=row_data['total'])
            
            # Настройка ширины
            chart_sheet.column_dimensions['A'].width = 35
            chart_sheet.column_dimensions['B'].width = 15
            
            # Создаем круговую диаграмму
            pie_chart = PieChart()
            pie_chart.title = "Распределение баллов по критериям"
            pie_chart.style = 10
            
            data_end_row = len(chart_data_rows) + 1
            data = Reference(chart_sheet, min_col=2, min_row=1, max_row=data_end_row, max_col=2)
            cats = Reference(chart_sheet, min_col=1, min_row=2, max_row=data_end_row)
            
            pie_chart.add_data(data, titles_from_data=True)
            pie_chart.set_categories(cats)
            
            pie_chart.width = 20
            pie_chart.height = 14
            
            chart_sheet.add_chart(pie_chart, "F2")
    
    return output, None