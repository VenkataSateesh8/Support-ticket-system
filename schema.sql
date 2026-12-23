CREATE TABLE IF NOT EXISTS users (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    email       VARCHAR(150) NOT NULL UNIQUE,
    role        ENUM('customer','agent','admin') NOT NULL,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  DATETIME NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tickets (
    id               INT AUTO_INCREMENT PRIMARY KEY,
    subject          VARCHAR(200) NOT NULL,
    description      TEXT NOT NULL,
    category         ENUM('technical','billing','account','general') NOT NULL DEFAULT 'general',
    priority         ENUM('low','medium','high','urgent') NOT NULL DEFAULT 'medium',
    status           ENUM('open','assigned','in_progress','on_hold','resolved','closed') NOT NULL DEFAULT 'open',
    customer_id      INT NOT NULL,
    agent_id         INT NULL,
    resolution_notes TEXT NULL,
    created_at       DATETIME NOT NULL,
    updated_at       DATETIME NOT NULL,
    due_at           DATETIME NOT NULL,
    resolved_at      DATETIME NULL,
    closed_at        DATETIME NULL,
    FOREIGN KEY (customer_id) REFERENCES users(id),
    FOREIGN KEY (agent_id) REFERENCES users(id),
    INDEX idx_status_priority (status, priority),
    INDEX idx_agent (agent_id),
    INDEX idx_resolved (resolved_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ticket_comments (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    ticket_id   INT NOT NULL,
    author_id   INT NOT NULL,
    body        TEXT NOT NULL,
    created_at  DATETIME NOT NULL,
    FOREIGN KEY (ticket_id) REFERENCES tickets(id) ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ticket_history (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    ticket_id   INT NOT NULL,
    field       VARCHAR(30) NOT NULL,
    old_value   VARCHAR(100) NULL,
    new_value   VARCHAR(100) NULL,
    changed_at  DATETIME NOT NULL,
    FOREIGN KEY (ticket_id) REFERENCES tickets(id) ON DELETE CASCADE
) ENGINE=InnoDB;
