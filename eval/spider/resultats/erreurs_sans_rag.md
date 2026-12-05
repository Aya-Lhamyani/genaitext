# Erreurs (sans RAG)

## S0096 · hard · car_1 · valeurs différentes

**Question** : What is the model of the car with the smallest amount of horsepower?

**Référence** : `SELECT T1.Model FROM CAR_NAMES AS T1 JOIN CARS_DATA AS T2 ON T1.MakeId = T2.Id ORDER BY T2.horsepower ASC LIMIT 1;`

1 ligne(s) ; début : ('amc',)

**Assistant** : `SELECT T1.Model FROM car_names AS T1 JOIN cars_data AS T2 ON T1.MakeId = T2.Id ORDER BY CAST(T2.Horsepower AS REAL) ASC LIMIT 1`

1 ligne(s) ; début : ('ford',)

## S0132 · extra · car_1 · valeurs différentes

**Question** : What is the largest amount of horsepower for the models with 3 cylinders and what make is it?

**Référence** : `SELECT T2.horsepower , T1.Make FROM CAR_NAMES AS T1 JOIN CARS_DATA AS T2 ON T1.MakeId = T2.Id WHERE T2.cylinders = 3 ORDER BY T2.horsepower DESC LIMIT 1;`

1 ligne(s) ; début : ('97', 'mazda rx2 coupe')

**Assistant** : `SELECT T1.Horsepower, T2.Make FROM cars_data AS T1 JOIN car_names AS T2 ON T1.Id = T2.MakeId WHERE T1.Cylinders = 3 ORDER BY CAST(T1.Horsepower AS REAL) DESC LIMIT 1`

1 ligne(s) ; début : ('110', 'mazda rx-4')

## S0153 · easy · car_1 · nombre de lignes différent

**Question** : In which years cars were produced weighing no less than 3000 and no more than 4000 ?

**Référence** : `select distinct year from cars_data where weight between 3000 and 4000;`

13 ligne(s) ; début : (1970,); (1971,); (1972,)

**Assistant** : `SELECT Year FROM cars_data WHERE Weight BETWEEN 3000 AND 4000`

107 ligne(s) ; début : (1970,); (1970,); (1970,)

## S0159 · hard · car_1 · valeurs différentes

**Question** : How many cars have a larger accelerate than the car with the largest horsepower?

**Référence** : `SELECT COUNT(*) FROM CARS_DATA WHERE Accelerate > ( SELECT Accelerate FROM CARS_DATA ORDER BY Horsepower DESC LIMIT 1 );`

1 ligne(s) ; début : (39,)

**Assistant** : `SELECT count(*) FROM cars_data WHERE Accelerate > (SELECT Accelerate FROM cars_data ORDER BY CAST(Horsepower AS REAL) DESC LIMIT 1)`

1 ligne(s) ; début : (399,)

## S0403 · hard · course_teach · nombre de lignes différent

**Question** : Show the name of the teacher for the math course.

**Référence** : `SELECT T3.Name FROM course_arrange AS T1 JOIN course AS T2 ON T1.Course_ID = T2.Course_ID JOIN teacher AS T3 ON T1.Teacher_ID = T3.Teacher_ID WHERE T2.Course = "Math"`

2 ligne(s) ; début : ('Kearsley Brown',); ('Vicente Carretero',)

**Assistant** : `SELECT T.Name FROM teacher AS T JOIN course_arrange AS CA ON T.Teacher_ID = CA.Teacher_ID JOIN course AS C ON CA.Course_ID = C.Course_ID WHERE C.Course = 'math'`

0 ligne(s) ; début : 

## S0448 · hard · wta_1 · nombre de colonnes différent

**Question** : What are the names of players who won in both 2013 and 2016?

**Référence** : `SELECT winner_name FROM matches WHERE YEAR = 2013 INTERSECT SELECT winner_name FROM matches WHERE YEAR = 2016`

5 ligne(s) ; début : ('Angelique Kerber',); ('Petra Kvitova',); ('Sara Errani',)

**Assistant** : `SELECT p.first_name, p.last_name FROM players p JOIN matches m1 ON p.player_id = m1.winner_id AND m1.year = 2013 JOIN matches m2 ON p.player_id = m2.winner_id AND m2.year = 2016 GROUP BY p.player_id, p.first_name, p.last_name`

5 ligne(s) ; début : ('Serena', 'Williams'); ('Victoria', 'Azarenka'); ('Angelique', 'Kerber')

## S0489 · medium · wta_1 · nombre de lignes différent

**Question** : Find the number of players for each hand type.

**Référence** : `SELECT count(*) , hand FROM players GROUP BY hand`

4 ligne(s) ; début : (954, ''); (487, 'L'); (5028, 'R')

**Assistant** : `SELECT hand, COUNT(*) AS player_count FROM players WHERE hand IS NOT NULL AND hand != '' GROUP BY hand;`

3 ligne(s) ; début : ('L', 487); ('R', 5028); ('U', 14193)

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

## S0580 · easy · student_transcripts_tracking · bon résultat, mauvais ordre

**Question** : What other details can you tell me about students in reverse alphabetical order?

**Référence** : `SELECT other_student_details FROM Students ORDER BY other_student_details DESC`

15 ligne(s) ; début : ('voluptatem',); ('rerum',); ('quia',)

**Assistant** : `SELECT other_student_details FROM Students ORDER BY last_name DESC, first_name DESC`

15 ligne(s) ; début : ('assumenda',); ('quia',); ('omnis',)

## S0584 · hard · student_transcripts_tracking · nombre de lignes différent

**Question** : What are the first names of the students who live in Haiti permanently or have the cell phone number 09700166582 ?

**Référence** : `select t1.first_name from students as t1 join addresses as t2 on t1.permanent_address_id = t2.address_id where t2.country = 'haiti' or t1.cell_mobile_number = '09700166582'`

1 ligne(s) ; début : ('Jarvis',)

**Assistant** : `SELECT T1.first_name FROM Students AS T1 JOIN Addresses AS T2 ON T1.permanent_address_id = T2.address_id WHERE T2.country = 'Haiti' OR T1.cell_mobile_number = '09700166582'`

4 ligne(s) ; début : ('Hobart',); ('Warren',); ('Jarvis',)

## S0906 · extra · network_1 · valeurs différentes

**Question** : What is the name of the high schooler who has the greatest number of likes?

**Référence** : `SELECT T2.name FROM Likes AS T1 JOIN Highschooler AS T2 ON T1.student_id = T2.id GROUP BY T1.student_id ORDER BY count(*) DESC LIMIT 1`

1 ligne(s) ; début : ('John',)

**Assistant** : `SELECT T1.name FROM Highschooler AS T1 JOIN Likes AS T2 ON T1.ID = T2.liked_id GROUP BY T2.liked_id ORDER BY COUNT(*) DESC LIMIT 1;`

1 ligne(s) ; début : ('Cassandra',)

## S0924 · hard · dog_kennels · nombre de lignes différent

**Question** : Which dogs have not cost their owner more than 1000 for treatment ? List the dog names .

**Référence** : `select name from dogs where dog_id not in ( select dog_id from treatments group by dog_id having sum(cost_of_treatment) > 1000 )`

12 ligne(s) ; début : ('Kacey',); ('Hipolito',); ('Mavis',)

**Assistant** : `SELECT T1.name FROM Dogs AS T1 JOIN Treatments AS T2 ON T1.dog_id = T2.dog_id GROUP BY T1.dog_id, T1.name HAVING SUM(T2.cost_of_treatment) <= 1000`

6 ligne(s) ; début : ('Kacey',); ('Hipolito',); ('Houston',)

## S1032 · medium · real_estate_properties · aucune requête (précision demandée ou vide)

**Question** : Show the property type descriptions of properties belonging to that code.

**Référence** : `SELECT T2.property_type_description FROM Properties AS T1 JOIN Ref_Property_Types AS T2 ON T1.property_type_code = T2.property_type_code GROUP BY T1.property_type_code`

5 ligne(s) ; début : ('Apartment, Flat, Condo, etc.',); ('Field, Meadow.',); ('House, Bungalow, etc.',)

**Assistant** : `(vide)`

erreur : requête vide
