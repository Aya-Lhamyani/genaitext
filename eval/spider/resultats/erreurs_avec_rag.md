# Erreurs (avec RAG)

## S0096 · hard · car_1 · valeurs différentes

**Question** : What is the model of the car with the smallest amount of horsepower?

**Référence** : `SELECT T1.Model FROM CAR_NAMES AS T1 JOIN CARS_DATA AS T2 ON T1.MakeId = T2.Id ORDER BY T2.horsepower ASC LIMIT 1;`

1 ligne(s) ; début : ('amc',)

**Assistant** : `SELECT T1.Model FROM model_list AS T1 JOIN car_names AS T2 ON T1.Model = T2.Model JOIN cars_data AS T3 ON T2.MakeId = T3.Id ORDER BY CAST(T3.Horsepower AS REAL) ASC LIMIT 1;`

1 ligne(s) ; début : ('ford',)

## S0106 · hard · car_1 · nombre de lignes différent

**Question** : What is the name of each continent and how many car makers are there in each one?

**Référence** : `SELECT T1.Continent , count(*) FROM CONTINENTS AS T1 JOIN COUNTRIES AS T2 ON T1.ContId = T2.continent JOIN car_makers AS T3 ON T2.CountryId = T3.Country GROUP BY T1.Continent;`

3 ligne(s) ; début : ('america', 4); ('asia', 7); ('europe', 11)

**Assistant** : `SELECT T1.Continent, COUNT(T2.Id) FROM continents AS T1 LEFT JOIN countries AS T3 ON T1.ContId = T3.Continent LEFT JOIN car_makers AS T2 ON T3.CountryId = T2.Country GROUP BY T1.ContId, T1.Continent`

5 ligne(s) ; début : ('america', 4); ('europe', 11); ('asia', 7)

## S0132 · extra · car_1 · valeurs différentes

**Question** : What is the largest amount of horsepower for the models with 3 cylinders and what make is it?

**Référence** : `SELECT T2.horsepower , T1.Make FROM CAR_NAMES AS T1 JOIN CARS_DATA AS T2 ON T1.MakeId = T2.Id WHERE T2.cylinders = 3 ORDER BY T2.horsepower DESC LIMIT 1;`

1 ligne(s) ; début : ('97', 'mazda rx2 coupe')

**Assistant** : `SELECT T1.Horsepower, T2.Make FROM cars_data AS T1 JOIN car_names AS T2 ON T1.Id = T2.MakeId WHERE T1.Cylinders = 3 ORDER BY CAST(T1.Horsepower AS REAL) DESC LIMIT 1;`

1 ligne(s) ; début : ('110', 'mazda rx-4')

## S0159 · hard · car_1 · valeurs différentes

**Question** : How many cars have a larger accelerate than the car with the largest horsepower?

**Référence** : `SELECT COUNT(*) FROM CARS_DATA WHERE Accelerate > ( SELECT Accelerate FROM CARS_DATA ORDER BY Horsepower DESC LIMIT 1 );`

1 ligne(s) ; début : (39,)

**Assistant** : `SELECT COUNT(*) FROM cars_data WHERE Accelerate > (SELECT Accelerate FROM cars_data ORDER BY CAST(Horsepower AS FLOAT) DESC LIMIT 1)`

1 ligne(s) ; début : (399,)

## S0403 · hard · course_teach · nombre de lignes différent

**Question** : Show the name of the teacher for the math course.

**Référence** : `SELECT T3.Name FROM course_arrange AS T1 JOIN course AS T2 ON T1.Course_ID = T2.Course_ID JOIN teacher AS T3 ON T1.Teacher_ID = T3.Teacher_ID WHERE T2.Course = "Math"`

2 ligne(s) ; début : ('Kearsley Brown',); ('Vicente Carretero',)

**Assistant** : `SELECT T1.Name FROM teacher AS T1 JOIN course_arrange AS T2 ON T1.Teacher_ID = T2.Teacher_ID JOIN course AS T3 ON T2.Course_ID = T3.Course_ID WHERE T3.Course = 'math'`

0 ligne(s) ; début : 

## S0448 · hard · wta_1 · nombre de colonnes différent

**Question** : What are the names of players who won in both 2013 and 2016?

**Référence** : `SELECT winner_name FROM matches WHERE YEAR = 2013 INTERSECT SELECT winner_name FROM matches WHERE YEAR = 2016`

5 ligne(s) ; début : ('Angelique Kerber',); ('Petra Kvitova',); ('Sara Errani',)

**Assistant** : `SELECT DISTINCT p.first_name, p.last_name FROM players p JOIN matches m ON p.player_id = m.winner_id WHERE m.year = 2013 INTERSECT SELECT DISTINCT p.first_name, p.last_name FROM players p JOIN matches m ON p.player_id = m.winner_id WHERE m.year = 2016`

5 ligne(s) ; début : ('Angelique', 'Kerber'); ('Petra', 'Kvitova'); ('Sara', 'Errani')

## S0546 · easy · student_transcripts_tracking · nombre de lignes différent

**Question** : What are the names of all courses that have some students enrolled?

**Référence** : `SELECT DISTINCT T1.course_name FROM Courses AS T1 JOIN Student_Enrolment_Courses AS T2 ON T1.course_id = T2.course_id`

10 ligne(s) ; début : ('la',); ('pl',); ('ai',)

**Assistant** : `SELECT DISTINCT c.course_name FROM Courses c JOIN Sections s ON c.course_id = s.course_id JOIN Student_Enrolment_Courses sec ON c.course_id = sec.course_id`

7 ligne(s) ; début : ('math',); ('nlp',); ('db',)

## S0561 · extra · student_transcripts_tracking · nombre de colonnes différent

**Question** : Which address holds the most number of students currently? List the address id and all lines.

**Référence** : `SELECT T1.address_id , T1.line_1 , T1.line_2 FROM Addresses AS T1 JOIN Students AS T2 ON T1.address_id = T2.current_address_id GROUP BY T1.address_id ORDER BY count(*) DESC LIMIT 1`

1 ligne(s) ; début : (9, '0643 Muller Vista', 'Suite 383')

**Assistant** : `SELECT T1.address_id, T1.line_1, T1.line_2, T1.line_3 FROM Addresses AS T1 JOIN Students AS T2 ON T1.address_id = T2.current_address_id GROUP BY T1.address_id ORDER BY COUNT(T2.student_id) DESC LIMIT 1;`

1 ligne(s) ; début : (9, '0643 Muller Vista', 'Suite 383', None)

## S0575 · extra · student_transcripts_tracking · valeurs différentes

**Question** : Find the semester when both Master students and Bachelor students got enrolled in.

**Référence** : `SELECT DISTINCT T2.semester_id FROM Degree_Programs AS T1 JOIN Student_Enrolment AS T2 ON T1.degree_program_id = T2.degree_program_id WHERE degree_summary_name = 'Master' INTERSECT SELECT DISTINCT T2.semester_id FROM Degree_Programs AS T1 JOIN Student_Enrolment AS T2 ON T1.degree_program_id = T2.degree_program_id WHERE degree_summary_name = 'Bachelor'`

1 ligne(s) ; début : (13,)

**Assistant** : `SELECT T1.semester_name FROM Semesters AS T1 JOIN Student_Enrolment AS T2 ON T1.semester_id = T2.semester_id JOIN Degree_Programs AS T3 ON T2.degree_program_id = T3.degree_program_id WHERE T3.degree_summary_name LIKE '%Master%' INTERSECT SELECT T1.semester_name FROM Semesters AS T1 JOIN Student_Enrolment AS T2 ON T1.semester_id = T2.semester_id JOIN Degree_Programs AS T3 ON T2.degree_program_id = T3.degree_program_id WHERE T3.degree_summary_name LIKE '%Bachelor%'`

1 ligne(s) ; début : ('fall 2018',)

## S0584 · hard · student_transcripts_tracking · nombre de lignes différent

**Question** : What are the first names of the students who live in Haiti permanently or have the cell phone number 09700166582 ?

**Référence** : `select t1.first_name from students as t1 join addresses as t2 on t1.permanent_address_id = t2.address_id where t2.country = 'haiti' or t1.cell_mobile_number = '09700166582'`

1 ligne(s) ; début : ('Jarvis',)

**Assistant** : `SELECT T1.first_name FROM Students AS T1 JOIN Addresses AS T2 ON T1.permanent_address_id = T2.address_id WHERE T2.country = 'Haiti' OR T1.cell_mobile_number = '09700166582'`

4 ligne(s) ; début : ('Hobart',); ('Warren',); ('Jarvis',)

## S0696 · medium · voter_1 · nombre de colonnes différent

**Question** : What are the number of votes from state 'NY' or 'CA'?

**Référence** : `SELECT count(*) FROM votes WHERE state = 'NY' OR state = 'CA'`

1 ligne(s) ; début : (3,)

**Assistant** : `SELECT state, COUNT(*) FROM VOTES WHERE state IN ('NY', 'CA') GROUP BY state`

2 ligne(s) ; début : ('CA', 1); ('NY', 2)

## S0760 · extra · world_1 · nombre de colonnes différent

**Question** : Find the city with the largest population that uses English.

**Référence** : `SELECT T1.Name , T1.Population FROM city AS T1 JOIN countrylanguage AS T2 ON T1.CountryCode = T2.CountryCode WHERE T2.Language = "English" ORDER BY T1.Population DESC LIMIT 1`

1 ligne(s) ; début : ('New York', 8008278)

**Assistant** : `SELECT T1.Name FROM city AS T1 JOIN countrylanguage AS T2 ON T1.CountryCode = T2.CountryCode WHERE T2.Language = 'English' ORDER BY T1.Population DESC LIMIT 1;`

1 ligne(s) ; début : ('New York',)

## S0906 · extra · network_1 · valeurs différentes

**Question** : What is the name of the high schooler who has the greatest number of likes?

**Référence** : `SELECT T2.name FROM Likes AS T1 JOIN Highschooler AS T2 ON T1.student_id = T2.id GROUP BY T1.student_id ORDER BY count(*) DESC LIMIT 1`

1 ligne(s) ; début : ('John',)

**Assistant** : `SELECT T1.name FROM Highschooler AS T1 JOIN Likes AS T2 ON T1.ID = T2.liked_id GROUP BY T2.liked_id ORDER BY COUNT(*) DESC LIMIT 1`

1 ligne(s) ; début : ('Cassandra',)

## S0924 · hard · dog_kennels · nombre de lignes différent

**Question** : Which dogs have not cost their owner more than 1000 for treatment ? List the dog names .

**Référence** : `select name from dogs where dog_id not in ( select dog_id from treatments group by dog_id having sum(cost_of_treatment) > 1000 )`

12 ligne(s) ; début : ('Kacey',); ('Hipolito',); ('Mavis',)

**Assistant** : `SELECT name FROM Dogs WHERE dog_id NOT IN (SELECT dog_id FROM Treatments GROUP BY dog_id HAVING SUM(cost_of_treatment) > 1000) AND dog_id IN (SELECT dog_id FROM Treatments);`

6 ligne(s) ; début : ('Kacey',); ('Hipolito',); ('Houston',)

## S1032 · medium · real_estate_properties · aucune requête (précision demandée ou vide)

**Question** : Show the property type descriptions of properties belonging to that code.

**Référence** : `SELECT T2.property_type_description FROM Properties AS T1 JOIN Ref_Property_Types AS T2 ON T1.property_type_code = T2.property_type_code GROUP BY T1.property_type_code`

5 ligne(s) ; début : ('Apartment, Flat, Condo, etc.',); ('Field, Meadow.',); ('House, Bungalow, etc.',)

**Assistant** : `(vide)`

erreur : requête vide
