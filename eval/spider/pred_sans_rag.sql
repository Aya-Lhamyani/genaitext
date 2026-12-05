SELECT AVG(Age), MIN(Age), MAX(Age) FROM singer WHERE Country = 'France'	concert_singer
SELECT count(*) FROM concert WHERE Stadium_ID = (SELECT Stadium_ID FROM stadium ORDER BY Capacity DESC LIMIT 1)	concert_singer
SELECT COUNT(DISTINCT PetType) FROM Pets	pets_1
SELECT COUNT(DISTINCT PetType) FROM Pets	pets_1
SELECT Major, Age FROM Student WHERE StuID NOT IN (SELECT T1.StuID FROM Has_Pet AS T1 JOIN Pets AS T2 ON T1.PetID = T2.PetID WHERE T2.PetType = 'cat')	pets_1
SELECT T1.LName FROM Student AS T1 JOIN Has_Pet AS T2 ON T1.StuID = T2.StuID JOIN Pets AS T3 ON T2.PetID = T3.PetID WHERE T3.PetType = 'cat' AND T3.pet_age = 3	pets_1
SELECT COUNT(*) FROM continents	car_1
SELECT T1.Model FROM car_names AS T1 JOIN cars_data AS T2 ON T1.MakeId = T2.Id ORDER BY CAST(T2.Horsepower AS REAL) ASC LIMIT 1	car_1
SELECT T1.Model FROM car_names AS T1 JOIN cars_data AS T2 ON T1.MakeId = T2.Id WHERE T2.Weight < (SELECT AVG(Weight) FROM cars_data)	car_1
SELECT T2.Make, T1.Year FROM cars_data AS T1 JOIN car_names AS T2 ON T1.Id = T2.MakeId WHERE T1.Year = (SELECT MIN(Year) FROM cars_data)	car_1
SELECT T1.Continent, COUNT(T2.Id) FROM continents AS T1 JOIN countries AS T3 ON T1.ContId = T3.Continent JOIN car_makers AS T2 ON T3.CountryId = T2.Country GROUP BY T1.ContId	car_1
SELECT T1.Continent, COUNT(T2.Id) FROM continents AS T1 JOIN countries AS T3 ON T1.ContId = T3.Continent JOIN car_makers AS T2 ON T3.CountryId = T2.Country GROUP BY T1.ContId, T1.Continent	car_1
SELECT T1.Accelerate FROM cars_data AS T1 INNER JOIN car_names AS T2 ON T1.Id = T2.MakeId WHERE T2.Make = 'amc hornet sportabout (sw)'	car_1
SELECT T1.Horsepower, T2.Make FROM cars_data AS T1 JOIN car_names AS T2 ON T1.Id = T2.MakeId WHERE T1.Cylinders = 3 ORDER BY CAST(T1.Horsepower AS REAL) DESC LIMIT 1	car_1
SELECT Year FROM cars_data WHERE Weight BETWEEN 3000 AND 4000	car_1
SELECT DISTINCT Year FROM cars_data WHERE Weight < 4000 INTERSECT SELECT DISTINCT Year FROM cars_data WHERE Weight > 3000	car_1
SELECT count(*) FROM cars_data WHERE Accelerate > (SELECT Accelerate FROM cars_data ORDER BY CAST(Horsepower AS REAL) DESC LIMIT 1)	car_1
SELECT Country FROM airlines WHERE Airline = 'JetBlue Airways'	flight_2
SELECT Abbreviation FROM airlines WHERE Airline = 'JetBlue Airways'	flight_2
SELECT Airline, Abbreviation FROM airlines WHERE Country = 'USA'	flight_2
SELECT AirportCode, AirportName FROM airports WHERE City = 'Anthony'	flight_2
SELECT COUNT(*) FROM flights	flight_2
SELECT T1.City FROM airports AS T1 JOIN flights AS T2 ON T1.AirportCode = T2.DestAirport GROUP BY T1.City ORDER BY COUNT(*) DESC LIMIT 1	flight_2
SELECT T1.City FROM airports AS T1 JOIN flights AS T2 ON T1.AirportCode = T2.SourceAirport GROUP BY T1.City ORDER BY count(*) DESC LIMIT 1	flight_2
SELECT T1.Airline, T2.Airline FROM flights AS T1 INNER JOIN flights AS T2 ON T1.Airline = T2.Airline WHERE T1.SourceAirport = 'APG' AND T2.SourceAirport = 'CVO'	flight_2
SELECT T1.Airline FROM airlines AS T1 JOIN flights AS T2 ON T1.uid = T2.Airline GROUP BY T1.uid, T1.Airline HAVING COUNT(*) < 200	flight_2
SELECT	employee_hire_evaluation
SELECT	employee_hire_evaluation
SELECT	employee_hire_evaluation
SELECT	employee_hire_evaluation
SELECT	employee_hire_evaluation
SELECT	employee_hire_evaluation
SELECT	employee_hire_evaluation
SELECT	employee_hire_evaluation
SELECT COUNT(*) FROM Documents	cre_Doc_Template_Mgt
SELECT DISTINCT Template_Type_Code FROM Templates	cre_Doc_Template_Mgt
SELECT T1.Template_Type_Code FROM Templates AS T1 JOIN Documents AS T2 ON T1.Template_ID = T2.Template_ID WHERE T2.Document_Name = 'Data base'	cre_Doc_Template_Mgt
SELECT T.Template_Type_Code FROM Templates AS T JOIN Documents AS D ON T.Template_ID = D.Template_ID GROUP BY T.Template_Type_Code ORDER BY COUNT(D.Document_ID) DESC LIMIT 1	cre_Doc_Template_Mgt
SELECT Template_Type_Code FROM Ref_Template_Types EXCEPT SELECT T.Template_Type_Code FROM Ref_Template_Types T JOIN Templates Tp ON T.Template_Type_Code = Tp.Template_Type_Code JOIN Documents D ON Tp.Template_ID = D.Template_ID	cre_Doc_Template_Mgt
SELECT Document_ID FROM Paragraphs GROUP BY Document_ID ORDER BY COUNT(Paragraph_ID) ASC LIMIT 1	cre_Doc_Template_Mgt
SELECT	course_teach
SELECT	course_teach
SELECT	course_teach
SELECT	museum_visit
SELECT	museum_visit
SELECT COUNT(DISTINCT loser_name) AS unique_loser_names_count FROM matches	wta_1
SELECT DISTINCT p.first_name, p.last_name FROM players p JOIN matches m1 ON p.player_id = m1.winner_id AND m1.year = 2013 JOIN matches m2 ON p.player_id = m2.winner_id AND m2.year = 2016	wta_1
SELECT p.first_name, p.last_name FROM players p JOIN matches m1 ON p.player_id = m1.winner_id AND m1.year = 2013 JOIN matches m2 ON p.player_id = m2.winner_id AND m2.year = 2016 GROUP BY p.player_id, p.first_name, p.last_name	wta_1
SELECT p.first_name, p.country_code FROM players p WHERE p.player_id IN (SELECT m.winner_id FROM matches m WHERE m.tourney_name = 'WTA Championships') AND p.player_id IN (SELECT m.winner_id FROM matches m WHERE m.tourney_name = 'Australian Open')	wta_1
SELECT COUNT(DISTINCT m.winner_id) AS count FROM matches m JOIN players p ON m.winner_id = p.player_id WHERE m.tourney_name LIKE '%WTA Championships%' AND p.hand = 'L'	wta_1
SELECT hand, COUNT(*) AS player_count FROM players WHERE hand IS NOT NULL AND hand != '' GROUP BY hand	wta_1
SELECT	battle_death
SELECT	student_transcripts_tracking
SELECT	student_transcripts_tracking
SELECT	student_transcripts_tracking
SELECT	student_transcripts_tracking
SELECT	student_transcripts_tracking
SELECT	student_transcripts_tracking
SELECT	student_transcripts_tracking
SELECT	student_transcripts_tracking
SELECT	student_transcripts_tracking
SELECT	student_transcripts_tracking
SELECT	student_transcripts_tracking
SELECT	tvshow
SELECT	tvshow
SELECT	tvshow
SELECT	tvshow
SELECT	tvshow
SELECT	poker_player
SELECT	poker_player
SELECT	poker_player
SELECT	voter_1
SELECT	world_1
SELECT	world_1
SELECT	world_1
SELECT	world_1
SELECT	world_1
SELECT	world_1
SELECT	orchestra
SELECT	orchestra
SELECT	orchestra
SELECT	orchestra
SELECT ID FROM Highschooler WHERE name = 'Kyle'	network_1
SELECT grade FROM Highschooler GROUP BY grade ORDER BY COUNT(ID) DESC LIMIT 1	network_1
SELECT name FROM Highschooler WHERE ID NOT IN (SELECT student_id FROM Friend)	network_1
SELECT T1.name FROM Highschooler AS T1 JOIN Likes AS T2 ON T1.ID = T2.liked_id GROUP BY T2.liked_id ORDER BY COUNT(*) DESC LIMIT 1	network_1
SELECT T1.name FROM Highschooler AS T1 JOIN Friend AS T2 ON T1.ID = T2.student_id WHERE T1.grade > 5 GROUP BY T1.ID, T1.name HAVING COUNT(T2.friend_id) >= 2	network_1
SELECT COUNT(*) FROM Likes JOIN Highschooler ON Likes.liked_id = Highschooler.ID WHERE Highschooler.name = 'Kyle'	network_1
SELECT	dog_kennels
SELECT	dog_kennels
SELECT	dog_kennels
SELECT	dog_kennels
SELECT	dog_kennels
SELECT	dog_kennels
SELECT	dog_kennels
SELECT	dog_kennels
SELECT	dog_kennels
SELECT	singer
SELECT	singer
SELECT	real_estate_properties
