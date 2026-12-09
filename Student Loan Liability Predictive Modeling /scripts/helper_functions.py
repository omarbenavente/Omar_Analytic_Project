"""These are helper functions"""
import sqlite3
import os
import pandas as pd
import numpy as np
import pyodbc
import subprocess
from sqlalchemy import create_engine
import pandas as pd
import subprocess
from io import StringIO
import re

def read_table_from_access(db_path, table_name):
    try:
        # Use mdb-export to extract the table as CSV
        result = subprocess.run(['mdb-export', db_path, table_name], capture_output=True, text=True)

        # Convert the output to a pandas DataFrame
        data = StringIO(result.stdout)
        df = pd.read_csv(data)

        return df
    except Exception as e:
        print(f"Error reading table {table_name}: {e}")
        return None


def get_sqlite_connection(path = "/Users/omarbenavente/Downloads/isye_6414_project.db"):
    connection = sqlite3.connect(path)
    return connection

def get_access_database_engine(db_path):
    engine = create_engine(f'access+pyodbc://@{db_path}')
    return engine


def create_ipeds_tables(folder_path = 'data/ipeds'):

    final_tables_df = pd.DataFrame()
    final_variables_df = pd.DataFrame()
    final_values_df = pd.DataFrame()
    final_metadata = pd.DataFrame()

    # loop through the file names in ipeds folder
    for filename in os.listdir(folder_path):
        file_path = os.path.join(folder_path, filename)

        # loop through the sheets in the excel file
        with pd.ExcelFile(file_path) as xls:
            # get all of the sheet names
            sheet_names = xls.sheet_names

            # get the specific sheet names that we need
            sheet_name_table = [x for x in sheet_names if 'Tables' in x][0]
            sheet_name_variables = [x for x in sheet_names if 'vartable' in x.lower()][0]
            sheet_name_values = [x for x in sheet_names if 'valuesets' in x.lower()][0]
            sheet_name_meta = [x for x in sheet_names if 'Meta' in x][0]

            # get the data from each sheet into a dataframe
            temp_table = pd.read_excel(file_path, sheet_name=sheet_name_table)
            temp_variables = pd.read_excel(file_path, sheet_name=sheet_name_variables)
            temp_values = pd.read_excel(file_path, sheet_name=sheet_name_values)
            temp_meta = pd.read_excel(file_path, sheet_name=sheet_name_meta)

            # get the year that this is associated with and add to the tables
            year_val = filename.split('IPEDS')[1][0:4]
            temp_table['year_value'] = year_val
            temp_variables['year_value'] = year_val
            temp_values['year_value'] = year_val
            temp_meta['year_value'] = year_val

            # concat them to the final tables
            final_tables_df = pd.concat([final_tables_df,temp_table])
            final_variables_df = pd.concat([final_variables_df,temp_variables])
            final_values_df = pd.concat([final_values_df,temp_values])
            final_metadata = pd.concat([final_metadata,temp_meta])
    # save the files back to dbeaver
    with get_sqlite_connection() as conn:
        final_tables_df.to_sql('table_definitions', conn, index=False, if_exists='replace')
        final_variables_df.to_sql('variables', conn, index=False, if_exists='replace')
        final_values_df.to_sql('values', conn, index=False, if_exists='replace')
        final_metadata.to_sql('meta', conn, index=False, if_exists='replace')

def move_ipeds_tables():

    # loop through the access dbs in the folder
    folder_path = 'data/ipeds_access_db'
    for filename in os.listdir(folder_path):
        if filename in ['.DS_Store']:
            print('nope')
        else:
            print('filename', filename)
            # get the db filename
            file_path = os.path.join(folder_path, filename)
            # get the tables in the access db
            result = subprocess.run(['mdb-tables', '-1', file_path], capture_output=True, text=True)
            tables = result.stdout.strip().split('\n')
            # get the year from the filename
            year_val = filename.split('IPEDS')[1][0:4]

            # loop through the tables
            for table in tables:
                # read the table
                table_data = read_table_from_access(file_path, table)
                try:
                    table_data['year_value'] = year_val
                    with get_sqlite_connection() as conn:
                        # write the table into the
                        table_data.to_sql('ipeds_'+table, conn, index=False, if_exists='replace')
                        print('done with table',table)
                except:
                    print('no table', table)

def load_college_scorecard_merged_data():
    # define the fields we want
    fields_to_get = [
        'UNITID', 'STABBR', 'TUITFTE', 'AGE_ENTRY',
        'DEP_STAT_PCT_IND','DEP_INC_PCT_M1','DEP_INC_PCT_M2','DEP_INC_PCT_H1','DEP_INC_PCT_H2',
        'FAMINC','MD_FAMINC','DEP_DEBT_MDN', 
    
        'HIGHDEG', 'MAIN',

        'DEBT_N', 'LO_INC_DEBT_N', 'MD_INC_DEBT_N', 'HI_INC_DEBT_N', 
        ]
    # loop through the merge files and concat them together
    folder_path = '/Users/omarbenavente/Downloads/College_Scorecard_Raw_Data_01162025'
    merged_all_years = pd.DataFrame()
    for filename in os.listdir(folder_path):
        if 'MERGE' in filename :
            print('filename', filename)
            # get the db filename
            file_path = os.path.join(folder_path, filename)
            # get the data
            df_temp = pd.read_csv(file_path)
            cols_to_keep = [x for x in df_temp.columns if x in fields_to_get]
            cols_not_found = [x for x in fields_to_get if x not in cols_to_keep]
            if len(cols_not_found) == 0:
                df_temp = df_temp[cols_to_keep]
                df_temp['year_val'] = filename.split('MERGED')[1][0:4]
                merged_all_years = pd.concat([merged_all_years, df_temp])
            else:
                print('ERROR!!!!')
    with get_sqlite_connection() as conn:
        merged_all_years.to_sql('college_score_merged', conn, if_exists='replace')
    return merged_all_years

def load_college_scorecard_field_of_study_data():
    study_fields_to_get = [
        'UNITID', 'STABBR','CIPCODE','CIPDESC','CREDDESC',

        'DEBT_MALE_PP_ANY_N',
        'DEBT_MALE_PP_ANY_MEAN',
        'DEBT_MALE_PP_ANY_MDN',
        'DEBT_NOTMALE_PP_ANY_N',
        'DEBT_NOTMALE_PP_ANY_MEAN',
        'DEBT_NOTMALE_PP_ANY_MDN',

        'DEBT_MALE_PP_EVAL_N',
        'DEBT_MALE_PP_EVAL_MEAN',
        'DEBT_MALE_PP_EVAL_MDN',
        'DEBT_NOTMALE_PP_EVAL_N',
        'DEBT_NOTMALE_PP_EVAL_MEAN',
        'DEBT_NOTMALE_PP_EVAL_MDN',

        'EARN_COUNT_MALE_WNE_1YR',
        'EARN_MALE_WNE_MDN_1YR',
        'EARN_COUNT_NOMALE_WNE_1YR',
        'EARN_NOMALE_WNE_MDN_1YR',


        'EARN_COUNT_MALE_NE_3YR',
        'EARN_MALE_NE_MDN_3YR',
        'EARN_COUNT_NOMALE_NE_3YR',
        'EARN_NOMALE_NE_MDN_3YR',


        'EARN_COUNT_MALE_WNE_4YR',
        'EARN_MALE_WNE_MDN_4YR',
        'EARN_COUNT_NOMALE_WNE_4YR',
        'EARN_NOMALE_WNE_MDN_4YR',

        'EARN_COUNT_MALE_WNE_5YR',
        'EARN_MALE_WNE_MDN_5YR',
        'EARN_COUNT_NOMALE_WNE_5YR',
        'EARN_NOMALE_WNE_MDN_5YR']
    # loop through the merge files and concat them together
    folder_path = 'data/College_Scorecard_Raw_Data_01162025'
    field_of_study_all = pd.DataFrame()
    for filename in os.listdir(folder_path):
        if 'FieldOfStudy' in filename :
            cols_to_keep = []
            print('filename', filename)
            # get the db filename
            file_path = os.path.join(folder_path, filename)
            # # get the data
            df_temp = pd.read_csv(file_path)
            cols_to_keep = [x for x in df_temp.columns if x in study_fields_to_get]
            cols_not_found = [x for x in cols_to_keep if x not in df_temp.columns]
            print(cols_not_found)
            if len(cols_not_found) == 0:
                df_temp = df_temp[cols_to_keep]
                df_temp['year_val'] = '20' + filename.split('FieldOfStudyData')[1][0:2]
                field_of_study_all = pd.concat([field_of_study_all, df_temp])
                del df_temp
            else:
                del df_temp
                print('ERROR!!!!')
    # pivot it so that we have 1 row =
    with get_sqlite_connection() as conn:
        field_of_study_all.to_sql('college_score__field_of_study',conn, if_exists='replace')
    return field_of_study_all


def get_ipeds_ef_data(conn):
    # loop through all of the tables and build a sql query for the data
    start_year = 2004
    end_year = 2023
    base_query = "SELECT UNITID, EFLEVEL as student_level, EFFTMEN as full_time_men, EFFTWOM as full_time_women, year_value FROM ipeds_EF{}"
    unioned_queries = []

    for year in range(start_year, end_year + 1):
        query = base_query.format(year)
        # Add the year as a constant in the query
        query = query.replace("year_value", str(year))
        unioned_queries.append(query)

    # Join the queries using UNION ALL
    full_query = "\nUNION ALL\n".join(unioned_queries)

    # fun the query
    ipeds_EF_data = pd.read_sql(full_query, conn )

    ipeds_EF_data.columns = ['UNITID','EF_student_level','EF_full_time_men','EF_full_time_women','year_value']
    return ipeds_EF_data

def get_ipeds_sfa_data(conn):

    # ## Student financial aid - SFA

    sf_tables = pd.read_sql("SELECT name  FROM sqlite_master WHERE type = 'table' and name LIKE '%ipeds_SFA%';", conn)
    sf_tables = sf_tables[~sf_tables['name'].str.contains('SFAV')]
    sf_tables = sf_tables[~sf_tables['name'].str.contains('P2')]
    unioned_queries = []

    base_query = """
    SELECT
        UNITID,year_value,
        SCFA1N AS total_students, -- Number of students in cohort
        SCFA1P AS percent_undergrad, -- Students in cohort as a percentage of all undergraduates
        SCFA12N AS count_in_state, -- Number of students in cohort who are in-state
        SCFA12P AS percent_instate, -- Percentage of students in cohort who are in-state
        SCFA13N AS count_out_of_state, -- Number of students in cohort who are out-of-state
        SCFA13P AS percent_out_of_state, -- Percentage of students in cohort who are out-of-state
        SCFA2 AS count_undergrad, -- Total number of undergraduates
        ANYAIDN AS count_with_aid, -- Number receiving any financial aid
        ANYAIDP AS percent_with_aid, -- Percentage receiving any financial aid
        FGRNT_N AS count_with_fed_grant, -- Number receiving federal grant aid
        FGRNT_P AS percent_with_fed_grant, -- Percentage receiving federal grant aid
        FGRNT_A AS avg_fed_grant_amount, -- Average amount of federal grant aid received
        SGRNT_N AS count_with_local_grant_aid, -- Number receiving state/local grant aid
        SGRNT_P AS percent_with_local_grant_aid, -- Percentage receiving state/local grant aid
        SGRNT_A AS avg_local_grant_amount, -- Average amount of state/local grant aid received
        IGRNT_N AS count_with_inst_grant_aid, -- Number receiving institutional grant aid
        IGRNT_P AS percent_with_inst_grant_aid, -- Percentage receiving institutional grant aid
        IGRNT_A AS avg_inst_grant_amount, -- Average amount of institutional grant aid received
        LOAN_N AS count_student_loan, -- Number receiving student loan aid
        LOAN_P AS percent_student_loan, -- Percentage receiving student loan aid
        LOAN_A AS avg_student_loan_amount -- Average amount of student loan aid received
    FROM {}"""

    for t in set(sf_tables['name']):
        query = base_query.format(t)
        unioned_queries.append(query)

    # Join the queries using UNION ALL
    full_query2 = "\nUNION ALL\n".join(unioned_queries)

    # fun the query
    ipeds_SFA_data = pd.read_sql(full_query2, conn )

    ipeds_SFA_data.head()

    ipeds_SFA_data.columns = ["SFA " + value if value not in ['year_value','UNITID'] else value for value in ipeds_SFA_data.columns]
    return ipeds_SFA_data

def get_ipeds_completions_data(conn):
    # # get the completions data by gender and field of study
    # get the variables and the tables
    unioned_queries = []
    for year in range(2004, 2024):
        year_short = str(year)[2:]
        year_str = str(year)
        var_query = f"""SELECT varName , varTitle, TableName
        FROM ipeds_vartable{year_short} iv
        WHERE  TableName  LIKE 'C{year_str}%A%'
        AND varTitle  LIKE '%total%men';"""

        var_temp_df = pd.read_sql(var_query, conn)

        var_temp_df['col_title'] = 'count_men'
        var_temp_df.loc[var_temp_df['varTitle'].str.contains('women'),'col_title'] = 'count_women'

        table_name = 'ipeds_' + var_temp_df['TableName'].iloc[0]
        select_parts = [f"{row['varName']} AS {row['col_title']}" for _, row in var_temp_df.iterrows()]
        query = 'SELECT UNITID , CIPCODE, year_value, ' + ', '.join(select_parts)
        query = query + ' FROM ' + table_name
        unioned_queries.append(query)

    full_query2 = "\nUNION ALL\n".join(unioned_queries)

    # fun the query
    ipeds_C_data = pd.read_sql(full_query2, conn )

    # format into 1 row is a year/university
    ipeds_C_data['CIP_Code_trunc'] = ipeds_C_data['CIPCODE'].astype(int)

    ipeds_C_data['total_count'] = ipeds_C_data['count_men'] + ipeds_C_data['count_women']
    ipeds_C_data['percent_women'] = ipeds_C_data['count_women'] /ipeds_C_data['total_count']

    ipeds_C_data_melted = ipeds_C_data.melt(id_vars=['UNITID', 'year_value','CIP_Code_trunc'],
                    value_vars=['count_women','total_count','percent_women'],
                    var_name='gender', value_name='count')
    ipeds_C_data_melted['combined_col'] = ipeds_C_data_melted['CIP_Code_trunc'].astype('str') + '_' + ipeds_C_data_melted['gender']

    ipeds_C_data_pivoted = ipeds_C_data_melted.pivot_table(index=['UNITID', 'year_value'],
                                columns='combined_col',
                                values='count',
                                aggfunc='sum').reset_index()

    return ipeds_C_data_pivoted

def get_ipeds_ic_data(conn):
    # ## Institional data
    unioned_queries = []
    for year in range(2004, 2024):
        base_query="""SELECT
            UNITID ,CASE
                WHEN CNTLAFFI = 1 THEN 'Public'
                WHEN CNTLAFFI = 2 THEN 'Private for-profit'
                WHEN CNTLAFFI = 3 THEN 'Private not-for-profit (no religious affiliation)'
                WHEN CNTLAFFI = 4 THEN 'Private not-for-profit (religious affiliation)'
                WHEN CNTLAFFI = -1 THEN 'Not reported'
                ELSE 'Unknown'
            END AS institution_type, APPLFEEU, year_value
            FROM ipeds_IC{} ii """

        query = base_query.format(year)
        unioned_queries.append(query)

    # Join the queries using UNION ALL
    full_query2 = "\nUNION ALL\n".join(unioned_queries)

    # fun the query
    ipeds_IC_data = pd.read_sql(full_query2, conn )

    return ipeds_IC_data

def get_ipeds_admission_data(conn):
    # ## Admisions data
    iped_admission_data = pd.DataFrame()
    # there is a different format for 2004-2014 and the remaining data. Do it in two steps
    for year in range (2004, 2014):
        base_query = f"""
            SELECT UNITID, year_value,
                ADMCON1, -- Secondary school GPA,
                ADMCON7,--	Admission test scores
                ADMSSNM AS admissions_men,--	Admissions men
                ADMSSNW AS admissions_women,--	Admissions women
                APPLCNM AS applicants_men,--	Applicants men
                APPLCNW	AS applicants_women, --Applicants women
                SATMT25 AS sat_math_25,--	SAT Math 25th percentile score
                SATMT75 AS sat_math_75,--	SAT Math 75th percentile score
                SATVR25 AS sat_verb_25,--	SAT Evidence-Based Reading and Writing 25th percentile score
                SATVR75 AS sat_verb_75--	SAT Evidence-Based Reading and Writing 75th percentile score
        FROM ipeds_IC{year} i"""
        year_short = str(year)[2:]

        df_temp = pd.read_sql(base_query, conn)

        lookup_query_1 = f"""
            SELECT Codevalue , valueLabel as highschool_gpa_required
            FROM ipeds_valuesets{year_short} iv
            WHERE TableName  = 'IC{year}'
            AND varName  = 'ADMCON1'"""

        lookup1 = pd.read_sql(lookup_query_1, conn)

        lookup_query_2   = f"""
            SELECT Codevalue , valueLabel as admission_considers_tests_scores
            FROM ipeds_valuesets{year_short} iv
            WHERE TableName  = 'IC{year}'
            AND varName  = 'ADMCON7'"""

        lookup2 = pd.read_sql(lookup_query_2, conn)

        # join the data together
        df_temp['ADMCON1'] = df_temp['ADMCON1'].astype('str')
        lookup1['Codevalue'] = lookup1['Codevalue'].astype('str')
        df_temp = pd.merge(
            df_temp,
            lookup1,
            left_on = 'ADMCON1',
            right_on='Codevalue'
        )

        # join the data together
        df_temp['ADMCON7'] = df_temp['ADMCON7'].astype('str')
        lookup2['Codevalue'] = lookup2['Codevalue'].astype('str')
        df_temp = pd.merge(
            df_temp,
            lookup2,
            left_on = 'ADMCON7',
            right_on='Codevalue'
        )
        # drop the columns we don't need anymore
        df_temp.drop(columns=['ADMCON1','ADMCON7','Codevalue_x','Codevalue_y'],inplace=True)

        # concatenate them together
        iped_admission_data = pd.concat([iped_admission_data,df_temp])

    for year in range(2014, 2024):
        base_query = f"""SELECT UNITID, year_value,
            ADMCON1, -- Secondary school GPA,
            ADMCON7,--	Admission test scores
            ADMSSNM AS admissions_men,--	Admissions men
            ADMSSNW AS admissions_women,--	Admissions women
            APPLCNM AS applicants_men,--	Applicants men
            APPLCNW	AS applicants_women, --Applicants women
            SATMT25 AS sat_math_25,--	SAT Math 25th percentile score
            SATMT75 AS sat_math_75,--	SAT Math 75th percentile score
            SATVR25 AS sat_verb_25,--	SAT Evidence-Based Reading and Writing 25th percentile score
            SATVR75 AS sat_verb_75--	SAT Evidence-Based Reading and Writing 75th percentile score
        FROM ipeds_ADM{year}
        """
        df_temp = pd.read_sql(base_query, conn)

        year_short = str(year)[2:]

        lookup_query_1 = f"""
            SELECT Codevalue , valueLabel as highschool_gpa_required
            FROM ipeds_valuesets{year_short} iv
            WHERE TableName  = 'ADM{year}'
            AND varName  = 'ADMCON1'"""

        lookup1 = pd.read_sql(lookup_query_1, conn)

        lookup_query_2   = f"""
            SELECT Codevalue , valueLabel as admission_considers_tests_scores
            FROM ipeds_valuesets{year_short} iv
            WHERE TableName  = 'ADM{year}'
            AND varName  = 'ADMCON7'"""

        lookup2 = pd.read_sql(lookup_query_2, conn)

        # join the data together
        df_temp['ADMCON1'] = df_temp['ADMCON1'].astype('str')
        lookup1['Codevalue'] = lookup1['Codevalue'].astype('str')
        df_temp = pd.merge(
            df_temp,
            lookup1,
            left_on = 'ADMCON1',
            right_on='Codevalue'
        )

        # join the data together
        df_temp['ADMCON7'] = df_temp['ADMCON7'].astype('str')
        lookup2['Codevalue'] = lookup2['Codevalue'].astype('str')
        df_temp = pd.merge(
            df_temp,
            lookup2,
            left_on = 'ADMCON7',
            right_on='Codevalue'
        )
        # drop the columns we don't need anymore
        df_temp.drop(columns=['ADMCON1','ADMCON7','Codevalue_x','Codevalue_y'],inplace=True)
        # concatenate them together
        iped_admission_data = pd.concat([iped_admission_data,df_temp])
    return iped_admission_data

def create_ipeds_data():
    # get the connection
    with get_sqlite_connection() as conn:
        ipeds_EF_data = get_ipeds_ef_data(conn)
        ipeds_SFA_data = get_ipeds_sfa_data(conn)
        ipeds_C_data_pivoted = get_ipeds_completions_data(conn)
        ipeds_IC_data = get_ipeds_ic_data(conn)
        iped_admission_data = get_ipeds_admission_data(conn)

    ipeds_EF_data['year_value'] = ipeds_EF_data['year_value'].astype('str')
    ipeds_SFA_data['year_value'] = ipeds_SFA_data['year_value'].astype('str')
    ipeds_C_data_pivoted['year_value'] = ipeds_C_data_pivoted['year_value'].astype('str')
    ipeds_IC_data['year_value'] = ipeds_IC_data['year_value'].astype('str')
    iped_admission_data['year_value'] = iped_admission_data['year_value'].astype('str')

    joined = pd.merge(
        ipeds_EF_data,
        ipeds_SFA_data,
        how = 'outer',
        on = ['UNITID','year_value']
    )

    joined = pd.merge(
        joined,
        ipeds_C_data_pivoted,
        how = 'outer',
        on = ['UNITID','year_value']
    )

    joined = pd.merge(
        joined,
        ipeds_IC_data,
        how = 'outer',
        on = ['UNITID','year_value']
    )

    joined = pd.merge(
        joined,
        iped_admission_data,
        how = 'outer',
        on = ['UNITID','year_value']
    )

    joined.to_sql('ipeds_data', conn)
    return joined


def get_abortions_by_state_year():
    file_path = 'data/United States_ historical abortion statistics by state.xlsx'
    abortion_stats_by_state = pd.DataFrame()
    with pd.ExcelFile(file_path) as xls:
        # get all of the sheet names
        sheet_names = xls.sheet_names
        sheet_names = [x for x in sheet_names if x != 'Sheet2']
        for sheet in sheet_names:
            df_temp = pd.read_excel(file_path, sheet_name=sheet, header=[0, 1])
            df_temp['state'] = sheet
            df_temp.columns = [
                'year',
                'live births',
                'abortions_reported_total',
                'abortions_reported_in_state',
                'abortionsreported_in_and_out_of_state',
                'abortions_agi_total',
                'abortions_agi_in_state',
                'abortions_agi_in_and_out_of_state',
                'abortions_all_in_state',
                'fetal_deaths',
                'abortion_ratio_in_state',
                'abortion_ratio_in_and_out_of_state',
                'abortion_percent_in_state',
                'abortion_percent_in_and_out_of_state',
                'abortion_rate_residents',
                'abortion_percent_merged_all_in_state',
                'abortion_rate_merged_all_in_state',
                'state']
            abortion_stats_by_state = pd.concat([abortion_stats_by_state,df_temp])
    abortion_stats_by_state['state'] = abortion_stats_by_state['state'].str.capitalize()
    return abortion_stats_by_state

def get_teen_pregnancy_data():
    file_path = 'data/TeenagePregnancyRate.xlsx'
    teen_pregnancy_data = pd.read_excel(file_path, sheet_name='Guttmacher')
    # clean the names of the columns
    teen_pregnancy_data.columns = ['state' if x == 'U.S. State' else x.split(', ')[2][0:4] for x in teen_pregnancy_data.columns ]
    # get rid of the values that we dont need at the end
    teen_pregnancy_data.drop(teen_pregnancy_data.tail(3).index, inplace=True)
    # get rid of weird data
    teen_pregnancy_data.replace('u', np.nan, inplace=True)

    # clean the values
    for c in [x for x in teen_pregnancy_data.columns if x != 'state']:
        teen_pregnancy_data[c] = [float(str(x).split('[')[0]) for x in teen_pregnancy_data[c].values]

    # remove the first row - its for the us total
    teen_pregnancy_data.drop(teen_pregnancy_data.head(1).index, inplace=True)
    # format into a better shape
    teen_pregnancy_data = teen_pregnancy_data.melt(id_vars=['state'], var_name='year', value_name='teen_pregnancy_rate')

    return teen_pregnancy_data

def get_teen_birthrates_data():
    file_path = 'data/TeenageBirthRate.xlsx'

    teen_birth_rate_df = pd.read_excel(file_path, sheet_name = 'Guttmacher')
    teen_birth_rate_df.columns = ['state' if x == 'U.S. State' else x.split(', ')[2][0:4] for x in teen_birth_rate_df.columns ]
    teen_birth_rate_df.drop(teen_birth_rate_df.tail(3).index, inplace=True)
    teen_birth_rate_df.drop(teen_birth_rate_df.head(1).index, inplace=True)
    teen_birth_rate_df = teen_birth_rate_df.melt(id_vars=['state'], var_name='year', value_name='teen_birth_rate')

    return teen_birth_rate_df

def get_all_healthcare_data():
    teen_birthrate_data = get_teen_birthrates_data()
    teen_pregnancy_data = get_teen_pregnancy_data()
    abortion_data = get_abortions_by_state_year()
    joined = pd.merge(
        teen_birthrate_data,
        teen_pregnancy_data,
        how = 'outer',
        on = ['state','year']
    )
    abortion_data['year'] = abortion_data['year'].astype(str)
    final = pd.merge(
        abortion_data,
        joined,
        how = 'outer',
        on = ['state','year']
    )
    return final

def get_state_data():
    state_data = pd.DataFrame(data={
        'state': [
            'Alabama', 'Alaska', 'Arizona', 'Arkansas', 'California', 'Colorado',
            'Connecticut', 'Delaware', 'Florida', 'Georgia', 'Hawaii', 'Idaho',
            'Illinois', 'Indiana', 'Iowa', 'Kansas', 'Kentucky', 'Louisiana',
            'Maine', 'Maryland', 'Massachusetts', 'Michigan', 'Minnesota',
            'Mississippi', 'Missouri', 'Montana', 'Nebraska', 'Nevada',
            'New Hampshire', 'New Jersey', 'New Mexico', 'New York',
            'North Carolina', 'North Dakota', 'Ohio', 'Oklahoma', 'Oregon',
            'Pennsylvania', 'Rhode Island', 'South Carolina', 'South Dakota',
            'Tennessee', 'Texas', 'Utah', 'Vermont', 'Virginia', 'Washington',
            'West Virginia', 'Wisconsin', 'Wyoming'
        ],
        'Abbreviation': [
            'AL', 'AK', 'AZ', 'AR', 'CA', 'CO', 'CT', 'DE', 'FL', 'GA', 'HI',
            'ID', 'IL', 'IN', 'IA', 'KS', 'KY', 'LA', 'ME', 'MD', 'MA', 'MI',
            'MN', 'MS', 'MO', 'MT', 'NE', 'NV', 'NH', 'NJ', 'NM', 'NY', 'NC',
            'ND', 'OH', 'OK', 'OR', 'PA', 'RI', 'SC', 'SD', 'TN', 'TX', 'UT',
            'VT', 'VA', 'WA', 'WV', 'WI', 'WY'
        ]
    })
    return state_data

def get_uuid_state_mapping():
    with get_sqlite_connection() as conn:
        scorecard_data = pd.read_sql('select * from college_score_merged', conn)
    scorecard_data = scorecard_data[['UNITID','STABBR']].drop_duplicates()
    scorecard_data.columns = ['UNITID','Abbreviation']
    state_data = get_state_data()

    scorecard_data = pd.merge(
        scorecard_data,
        state_data,
        on = 'Abbreviation'
    )
    scorecard_data.drop(columns=['Abbreviation'], inplace=True)

    return scorecard_data

def get_college_score_merged():
    with get_sqlite_connection() as conn:
        scorecard_data = pd.read_sql('select * from college_score_merged', conn)
    # clean it up some
    state_data = get_state_data()
    # drop index column
    scorecard_data.drop(columns=['index'], inplace=True)
    # replace PS with np.nan
    scorecard_data.replace('PS',None, inplace=True)

    # loop through the columns and convert to float
    cols_to_loop = [x for x in scorecard_data.columns if x not in ['UNITID','STABBR','year_val']]
    for c in cols_to_loop:
        scorecard_data[c] = scorecard_data[c].astype(float)
    # summarize the data to be year and state level
    scorecard_data_summarized = scorecard_data.groupby(['year_val','STABBR']).agg(
        {
            'PCTPELL':['mean'],
            'DEP_INC_PCT_LO':['mean'],
            'IND_INC_PCT_LO':['mean'],
            'DEP_INC_PCT_M1':['mean'],
            'DEP_INC_PCT_M2':['mean'],
            'IND_INC_PCT_M1':['mean'],
            'IND_INC_PCT_M2':['mean'],
            'FEMALE_YR4_N':['sum'],
            'MALE_YR4_N':['sum'],
            'PELL_DEBT_MDN':['median'],
            'FEMALE_DEBT_MDN':['median'],
            'MALE_DEBT_MDN':['median'],
            'FEMALE_DEBT_N':['sum'],
            'MALE_DEBT_N':['sum'],
            'FAMINC':['median'],
            'PLUS_DEBT_ALL_MALE_N':['sum'],
            'PLUS_DEBT_ALL_MALE_MD':['median'],
            'PLUS_DEBT_ALL_NOMALE_N':['sum'],
            'PLUS_DEBT_ALL_NOMALE_MD':['median'],
            'MD_EARN_WNE_MALE0_P6':['median'],
            'MD_EARN_WNE_MALE1_P6':['median'],
            'MD_EARN_WNE_MALE0_P10':['median'],
            'MD_EARN_WNE_MALE1_P10':['median'],
        }
    ).reset_index()
    scorecard_data_summarized.columns = ['_'.join(col).strip() for col in scorecard_data_summarized.columns.values]
    # join with the states so that we can do joins later
    scorecard_data_summarized = pd.merge(
        scorecard_data_summarized,
        state_data,
        how = 'inner', # this is going to remove guam, puerto rico, etc
        left_on=  'STABBR_',
        right_on='Abbreviation'
    )

    # drop columns we dont
    scorecard_data_summarized.drop(columns=['STABBR_','Abbreviation'], inplace=True)

    # rename some columns so that they are more readable
    scorecard_data_summarized.rename(
        columns={
        'year_val_': 'year',
        'PCTPELL_mean': 'avg_percent_pell_grant_recipients',
        'DEP_INC_PCT_LO_mean': 'avg_percent_low_income_dependent_students',
        'IND_INC_PCT_LO_mean': 'avg_percent_low_income_independent_students',
        'DEP_INC_PCT_M1_mean': 'avg_percent_middle_income_low_dependent_students',
        'DEP_INC_PCT_M2_mean': 'avg_percent_middle_income_high_dependent_students',
        'IND_INC_PCT_M1_mean': 'avg_percent_middle_income_low_independent_students',
        'IND_INC_PCT_M2_mean': 'avg_percent_middle_income_high_independent_students',
        'FEMALE_YR4_N_sum': 'total_female_undergraduates_4_year',
        'MALE_YR4_N_sum': 'total_male_undergraduates_4_year',
        'PELL_DEBT_MDN_median': 'median_debt_pell_grant_recipients',
        'FEMALE_DEBT_MDN_median': 'median_debt_female_students',
        'MALE_DEBT_MDN_median': 'median_debt_male_students',
        'FEMALE_DEBT_N_sum': 'total_female_students_with_debt',
        'MALE_DEBT_N_sum': 'total_male_students_with_debt',
        'FAMINC_median': 'median_family_income_fafsa',
        'PLUS_DEBT_ALL_MALE_N_sum': 'total_male_students_with_parent_plus_loans',
        'PLUS_DEBT_ALL_MALE_MD_median': 'median_parent_plus_loan_males',
        'PLUS_DEBT_ALL_NOMALE_N_sum': 'total_nonmale_students_with_parent_plus_loans',
        'PLUS_DEBT_ALL_NOMALE_MD_median': 'median_parent_plus_loan_nonmales',
        'MD_EARN_WNE_MALE0_P6_median': 'median_earnings_male_noncompleters_6_years',
        'MD_EARN_WNE_MALE1_P6_median': 'median_earnings_male_completers_6_years',
        'MD_EARN_WNE_MALE0_P10_median': 'median_earnings_male_noncompleters_10_years',
        'MD_EARN_WNE_MALE1_P10_median': 'median_earnings_male_completers_10_years',
        'state': 'state'
    }, inplace=True
    )


    return scorecard_data_summarized

def get_ipeds_data():
    with get_sqlite_connection() as conn:
        ipeds_data = pd.read_sql('select * from ipeds_data', conn)

    # get the state name for joining
    uuid_state_mapping = get_uuid_state_mapping()

    ipeds_data = pd.merge(
        ipeds_data,
        uuid_state_mapping,
        on = 'UNITID'
    )

    # drop index column
    ipeds_data.drop(columns=['index'],inplace=True)

    # rename the year to year
    ipeds_data.rename(columns={'year_value':'year'},inplace=True)

    # make the columns a little better
    ipeds_data.columns = [x.replace(' ','_').lower() if x != 'UNITID' else x for x in ipeds_data.columns]

    ipeds_data_summarized = ipeds_data.groupby(['state','year']).agg({
        'ef_full_time_men':['sum'],
        'ef_full_time_women':['sum'],
        'sfa_total_students':['sum'],
        'sfa_percent_undergrad':['mean'],
        'sfa_count_in_state':['sum'],
        'sfa_percent_instate':['mean'],
        'sfa_count_out_of_state':['sum'],
        'sfa_percent_out_of_state':['mean'],
        'sfa_count_undergrad':['sum'],
        'sfa_count_with_aid':['sum'],
        'sfa_percent_with_aid':['mean'],
        'sfa_count_with_fed_grant':['sum'],
        'sfa_percent_with_fed_grant':['mean'],
        'sfa_avg_fed_grant_amount':['mean'],
        'sfa_count_with_local_grant_aid':[],
        'sfa_percent_with_local_grant_aid':['mean'],
        'sfa_avg_local_grant_amount':['mean'],
        'sfa_count_with_inst_grant_aid':['sum'],
        'sfa_percent_with_inst_grant_aid':['mean'],
        'sfa_avg_inst_grant_amount':['mean'],
        'sfa_count_student_loan':['sum'],
        'sfa_percent_student_loan':['mean'],
        'sfa_avg_student_loan_amount':['mean'],
        '10_count_women':['sum'],
        '10_percent_women':['mean'],
        '10_total_count':['sum'],
        '11_count_women':['sum'],
        '11_percent_women':['mean'],
        '11_total_count':['sum'],
        '12_count_women':['sum'],
        '12_percent_women':['mean'],
        '12_total_count':['sum'],
        '13_count_women':['sum'],
        '13_percent_women':['mean'],
        '13_total_count':['sum'],
        '14_count_women':['sum'],
        '14_percent_women':['mean'],
        '14_total_count':['sum'],
        '15_count_women':['sum'],
        '15_percent_women':['mean'],
        '15_total_count':['sum'],
        '16_count_women':['sum'],
        '16_percent_women':['mean'],
        '16_total_count':['sum'],
        '19_count_women':['sum'],
        '19_percent_women':['mean'],
        '19_total_count':['sum'],
        '1_count_women':['sum'],
        '1_percent_women':['mean'],
        '1_total_count':['sum'],
        '22_count_women':['sum'],
        '22_percent_women':['mean'],
        '22_total_count':['sum'],
        '23_count_women':['sum'],
        '23_percent_women':['mean'],
        '23_total_count':['sum'],
        '24_count_women':['sum'],
        '24_percent_women':['mean'],
        '24_total_count':['sum']
        }).reset_index()

    ipeds_data_summarized.columns = ['_'.join(col).strip() for col in ipeds_data_summarized.columns.values]
    ipeds_data_summarized.rename(columns={
        'state_':'state',
        'year_':'year'
    }, inplace=True)
    return ipeds_data_summarized

def setup_first_time():
    # join them together into something useful
    move_ipeds_tables()
    create_ipeds_data()
    load_college_scorecard_merged_data()
    load_college_scorecard_merged_data()

def create_state_level_data():
    scorecard_data = get_college_score_merged()
    ipeds_data = get_ipeds_data()
    health_data = get_all_healthcare_data()

    # join everything together for reals yo!
    joined = pd.merge(
        scorecard_data,
        health_data,
        how = 'outer',
        on = ['state','year']
    )
    joined2 = pd.merge(
        joined,
        ipeds_data,
        how = 'outer',
        on = ['state','year']
    )
    with get_sqlite_connection() as conn:
        joined2.to_sql('state_level_raw_data', conn, if_exists='replace')


def get_state_level_raw_data():
    with get_sqlite_connection() as conn:
        res = pd.read_sql('select * from state_level_raw_data', conn)
    return res
# create_state_level_data()
# test = get_state_level_raw_data()
# print(test)