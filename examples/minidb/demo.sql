-- A small library: run with   python3 main.py -f demo.sql
CREATE TABLE authors (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    born DATE,
    country VARCHAR(40) DEFAULT 'unknown'
);
CREATE TABLE books (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    author_id INTEGER,
    year INTEGER,
    price REAL,
    in_print BOOLEAN DEFAULT TRUE
);
INSERT INTO authors (name, born, country) VALUES
    ('Karel Čapek', '1890-01-09', 'Czechia'),
    ('Jane Austen', '1775-12-16', 'England'),
    ('Jules Verne', '1828-02-08', 'France'),
    ('Mary Shelley', '1797-08-30', 'England'),
    ('Nobody''s Child', NULL, NULL);
INSERT INTO books (title, author_id, year, price, in_print) VALUES
    ('R.U.R.', 1, 1920, 8.5, TRUE),
    ('War with the Newts', 1, 1936, 11, TRUE),
    ('Pride and Prejudice', 2, 1813, 9.99, TRUE),
    ('Emma', 2, 1815, 7.25, TRUE),
    ('Persuasion', 2, 1817, NULL, FALSE),
    ('Around the World in 80 Days', 3, 1872, 10, TRUE),
    ('The Mysterious Island', 3, 1875, 14.75, FALSE),
    ('Frankenstein', 4, 1818, 6.4, TRUE),
    ('Beowulf', NULL, NULL, 5, TRUE);
.tables
.schema authors
.schema books
SELECT * FROM authors;
SELECT title, year FROM books WHERE year BETWEEN 1810 AND 1820 AND NOT title LIKE 'e%' ORDER BY year DESC;
SELECT a.name, COUNT(b.id) AS books, SUM(b.price) total, MIN(b.year), ROUND(AVG(b.price), 1) AS average
FROM authors a LEFT JOIN books b ON b.author_id = a.id
GROUP BY a.name HAVING COUNT(b.id) <> 2 ORDER BY books DESC, a.name;
SELECT country, GROUP_CONCAT(DISTINCT name) AS names, COUNT(DISTINCT country)
FROM authors GROUP BY country ORDER BY 1;
SELECT title, CASE WHEN price IS NULL THEN 'sold out' WHEN price < 8 THEN 'cheap' ELSE 'normal' END AS class
FROM books ORDER BY price, title LIMIT 5 OFFSET 1;
SELECT DISTINCT in_print, year / 100 * 100 AS century FROM books WHERE year % 2 = 0 ORDER BY 2, 1;
CREATE INDEX books_by_year ON books (year);
EXPLAIN SELECT title FROM books WHERE year >= 1870 AND in_print;
SELECT title FROM books WHERE year >= 1870 AND in_print;
EXPLAIN SELECT upper(b.title), a.name FROM books b JOIN authors a ON a.id = b.author_id
        WHERE b.price > 8 AND a.country = 'England' ORDER BY b.year LIMIT 3;
SELECT upper(b.title), a.name FROM books b JOIN authors a ON a.id = b.author_id
WHERE b.price > 8 AND a.country = 'England' ORDER BY b.year LIMIT 3;
SELECT a.name, b.name FROM authors a, authors b WHERE a.id < b.id AND a.country = b.country;
.mode csv
SELECT id, title, price FROM books WHERE id IN (1, 3, 5, NULL) OR title LIKE '%island';
.mode json
SELECT name, born, year(born) y, born < '1800-01-01' AS old FROM authors WHERE id >= 4;
.mode table
UPDATE books SET price = price * 1.1, in_print = FALSE WHERE author_id = 2;
SELECT title, price, in_print FROM books WHERE author_id = 2;
BEGIN;
DELETE FROM books WHERE year < 1900;
INSERT INTO authors (name) VALUES ('Somebody New');
SELECT COUNT(*) FROM books;
ROLLBACK;
SELECT COUNT(*), COUNT(year), MAX(title) FROM books;
SELECT country, id FROM authors WHERE name LIKE 'somebody%';
SELECT 1 + 2 * 3, 7 / 2, 8 / 2, -5 % 3, 'a' || 1 || TRUE, substr('database', 5), substr('database', -4, 2),
       coalesce(NULL, NULL, 'x'), nullif(3, 3), 1 / 0, NOT NULL, NULL OR TRUE, 1e3;
INSERT INTO authors (name) VALUES ('Jane Austen');
INSERT INTO books (title, year) VALUES ('Fine', 2000), ('Bad', 'soon');
SELECT title FROM books WHERE title = 'Fine';
INSERT INTO books (year) VALUES (2001);
SELECT nothing FROM books;
SELECT id FROM books b JOIN authors a ON a.id = b.author_id;
SELECT * FROM shops;
SELECT title FROM books WHERE price;
SELECT title FROM books WHERE title > 5;
SELECT upper(title, 2) FROM books;
SELECT year('text');
SELECT title
FROM books WHERE
  price >> 5;
SELECT 'open;
CREATE TABLE books (x INTEGER);
CREATE TABLE x (a INTEGER, b TEXT, a REAL);
CREATE TABLE y (a WHATEVER);
COMMIT;
DROP TABLE IF EXISTS shops;
DROP TABLE books;
.tables
.nonsense
.quit
SELECT 'never reached';
