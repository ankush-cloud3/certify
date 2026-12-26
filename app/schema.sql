-- Run once:  python -m app.admin init-db
CREATE TABLE IF NOT EXISTS clubs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  code CHAR(2) NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_club_code (code),
  UNIQUE KEY uq_club_name (name)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS club_heads (
  id INT AUTO_INCREMENT PRIMARY KEY,
  club_id INT NOT NULL,
  email VARCHAR(190) NOT NULL,
  full_name VARCHAR(120) NULL,
  password_hash VARCHAR(255) NOT NULL,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  google_refresh_token TEXT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_head_email (email),
  FOREIGN KEY (club_id) REFERENCES clubs(id)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS events (
  id INT AUTO_INCREMENT PRIMARY KEY,
  club_head_id INT NOT NULL,
  name VARCHAR(160) NOT NULL,
  event_date DATE NOT NULL,
  image_file VARCHAR(200) NULL,
  sheet_file VARCHAR(200) NULL,
  blueprint_file VARCHAR(200) NULL,
  base_ready TINYINT(1) NOT NULL DEFAULT 0,
  area_x DOUBLE NULL, area_y DOUBLE NULL, area_w DOUBLE NULL, area_h DOUBLE NULL,
  text_participant TEXT NOT NULL,
  text_winner TEXT NOT NULL,
  font_key VARCHAR(20) NOT NULL DEFAULT 'serif',
  text_color CHAR(7) NOT NULL DEFAULT '#1B1B1B',
  qr_position VARCHAR(20) NOT NULL DEFAULT 'under_id',
  drive_folder_url VARCHAR(500) NULL,
  drive_folder_id VARCHAR(120) NULL,
  status ENUM('draft','generating','generated') NOT NULL DEFAULT 'draft',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  KEY ix_event_head (club_head_id),
  FOREIGN KEY (club_head_id) REFERENCES club_heads(id)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS certificates (
  id INT AUTO_INCREMENT PRIMARY KEY,
  event_id INT NOT NULL,
  cert_id CHAR(15) NOT NULL,
  student_name VARCHAR(160) NOT NULL,
  usn VARCHAR(30) NOT NULL,
  email VARCHAR(190) NULL,
  kind ENUM('participant','winner') NOT NULL,
  position TINYINT NULL,
  pdf_file VARCHAR(200) NOT NULL,
  drive_file_id VARCHAR(120) NULL,
  drive_url VARCHAR(500) NULL,
  status ENUM('valid','withdrawn') NOT NULL DEFAULT 'valid',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_cert_id (cert_id),
  KEY ix_cert_event (event_id),
  FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
