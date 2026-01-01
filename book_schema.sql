-- Database schema for YadaYah Book App

-- Author table
CREATE TABLE author (
    id SERIAL PRIMARY KEY,
    first_name VARCHAR(50),
    last_name VARCHAR(50),
    alias VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Category table
CREATE TABLE category (
    id SERIAL PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Book table
CREATE TABLE book (
    id SERIAL PRIMARY KEY,
    category_id INTEGER REFERENCES category(id) ON DELETE SET NULL,
    author_id INTEGER REFERENCES author(id) ON DELETE SET NULL,
    title VARCHAR(50) NOT NULL,
    alias VARCHAR(100),
    description TEXT,
    page_count INTEGER,
    url VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Content table (verses)
CREATE TABLE content (
    id SERIAL PRIMARY KEY,
    book_id INTEGER REFERENCES book(id) ON DELETE CASCADE,
    chapter_number INTEGER NOT NULL,
    verse_number INTEGER NOT NULL,
    book_page_number INTEGER,
    english_text TEXT NOT NULL,
    hebrew_text TEXT,
    tag VARCHAR(250),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(book_id, chapter_number, verse_number)
);

-- Tag table
CREATE TABLE tag (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) NOT NULL UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- HebrewWord table
CREATE TABLE hebrew_word (
    id SERIAL PRIMARY KEY,
    content_id INTEGER REFERENCES content(id) ON DELETE CASCADE,
    word TEXT NOT NULL,
    meaning TEXT,
    root VARCHAR(100),
    ancient_characters VARCHAR(100),
    modern_characters VARCHAR(100),
    strong_number INTEGER,
    part_of_speech VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Glossary table
CREATE TABLE glossary (
    id SERIAL PRIMARY KEY,
    book_id INTEGER REFERENCES book(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for performance
CREATE INDEX idx_book_category ON book(category_id);
CREATE INDEX idx_book_author ON book(author_id);
CREATE INDEX idx_content_book ON content(book_id);
CREATE INDEX idx_content_chapter_verse ON content(book_id, chapter_number, verse_number);
CREATE INDEX idx_hebrewword_content ON hebrew_word(content_id);
CREATE INDEX idx_glossary_book ON glossary(book_id);
CREATE INDEX idx_tag_name ON tag(name);