CREATE DATABASE IF NOT EXISTS college_exam_seating
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE college_exam_seating;

CREATE TABLE IF NOT EXISTS users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(80) NOT NULL UNIQUE,
  full_name VARCHAR(120) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('admin','staff') NOT NULL DEFAULT 'staff',
  active TINYINT(1) NOT NULL DEFAULT 1,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS departments (
  id INT AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(20) NOT NULL UNIQUE,
  name VARCHAR(120) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS students (
  id INT AUTO_INCREMENT PRIMARY KEY,
  register_no VARCHAR(40) NOT NULL UNIQUE,
  full_name VARCHAR(120) NOT NULL,
  department_id INT NOT NULL,
  year_of_study TINYINT NOT NULL,
  section VARCHAR(20) DEFAULT '',
  active TINYINT(1) NOT NULL DEFAULT 1,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_student_department FOREIGN KEY (department_id)
    REFERENCES departments(id) ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS halls (
  id INT AUTO_INCREMENT PRIMARY KEY,
  hall_name VARCHAR(80) NOT NULL UNIQUE,
  building VARCHAR(100) DEFAULT '',
  rows_count INT NOT NULL,
  columns_count INT NOT NULL,
  active TINYINT(1) NOT NULL DEFAULT 1,
  CHECK (rows_count > 0 AND columns_count > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS examinations (
  id INT AUTO_INCREMENT PRIMARY KEY,
  exam_name VARCHAR(150) NOT NULL,
  exam_date DATE NOT NULL,
  session ENUM('FN','AN') NOT NULL,
  subject_code VARCHAR(40) DEFAULT '',
  subject_name VARCHAR(150) DEFAULT '',
  status ENUM('draft','allocated','finalized') NOT NULL DEFAULT 'draft',
  created_by INT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_exam_creator FOREIGN KEY (created_by) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS exam_students (
  exam_id INT NOT NULL,
  student_id INT NOT NULL,
  PRIMARY KEY (exam_id, student_id),
  CONSTRAINT fk_es_exam FOREIGN KEY (exam_id) REFERENCES examinations(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_es_student FOREIGN KEY (student_id) REFERENCES students(id)
    ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS allocations (
  id INT AUTO_INCREMENT PRIMARY KEY,
  exam_id INT NOT NULL,
  student_id INT NOT NULL,
  hall_id INT NOT NULL,
  seat_row INT NOT NULL,
  seat_column INT NOT NULL,
  allocation_method VARCHAR(30) NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_exam_student (exam_id, student_id),
  UNIQUE KEY uq_exam_hall_seat (exam_id, hall_id, seat_row, seat_column),
  CONSTRAINT fk_alloc_exam FOREIGN KEY (exam_id) REFERENCES examinations(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_alloc_student FOREIGN KEY (student_id) REFERENCES students(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_alloc_hall FOREIGN KEY (hall_id) REFERENCES halls(id)
    ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS activity_logs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NULL,
  action VARCHAR(180) NOT NULL,
  details TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_log_user FOREIGN KEY (user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB;
