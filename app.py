import os
import re
import pandas as pd
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from config import Config
import unicodedata
import xml.etree.ElementTree as ET
from xml.dom import minidom
from sqlalchemy.exc import SQLAlchemyError

app = Flask(__name__)
app.config.from_object(Config)
db = SQLAlchemy(app)

# Database Models
class Author(db.Model):
    __tablename__ = 'author'
    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(50))
    last_name = db.Column(db.String(50))
    alias = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    books = db.relationship('Book', backref='author', lazy=True)

class Category(db.Model):
    __tablename__ = 'category'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    books = db.relationship('Book', backref='category', lazy=True)

class Book(db.Model):
    __tablename__ = 'book'
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    author_id = db.Column(db.Integer, db.ForeignKey('author.id'))
    title = db.Column(db.String(50), nullable=False)
    alias = db.Column(db.String(100))
    description = db.Column(db.Text)
    page_count = db.Column(db.Integer)
    url = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    contents = db.relationship('Content', backref='book', cascade='all, delete-orphan', lazy=True)
    glossaries = db.relationship('Glossary', backref='book', cascade='all, delete-orphan', lazy=True)

class Content(db.Model):
    __tablename__ = 'content'
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    chapter_number = db.Column(db.Integer, nullable=False)
    verse_number = db.Column(db.Integer, nullable=False)
    book_page_number = db.Column(db.Integer)
    english_text = db.Column(db.Text, nullable=False)
    hebrew_text = db.Column(db.Text)
    tag = db.Column(db.String(250))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    hebrew_words = db.relationship('HebrewWord', backref='content', cascade='all, delete-orphan', lazy=True)
    
    __table_args__ = (db.UniqueConstraint('book_id', 'chapter_number', 'verse_number', 
                      name='uix_book_chapter_verse'),)

class HebrewWord(db.Model):
    __tablename__ = 'hebrew_word'
    id = db.Column(db.Integer, primary_key=True)
    content_id = db.Column(db.Integer, db.ForeignKey('content.id'), nullable=False)
    word = db.Column(db.String(100), nullable=False)
    meaning = db.Column(db.String(250))
    root = db.Column(db.String(100))
    ancient_characters = db.Column(db.String(100))
    modern_characters = db.Column(db.String(100))
    strong_number = db.Column(db.Integer)
    part_of_speech = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Tag(db.Model):
    __tablename__ = 'tag'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False, unique=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Glossary(db.Model):
    __tablename__ = 'glossary'
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# Helper Functions
def allowed_file(filename):
    """Check if file extension is allowed"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in {'tsv', 'txt'}

def parse_hebrew_text(text):
    """
    Parse text in format "So (wa – actually) this came to be (hayah – in existence)"
    Returns: (english_text, hebrew_text, hebrew_words)
    where hebrew_words is a list of dicts with 'word' and 'meaning'
    """
    # Remove special characters that might be causing issues
    text = unicodedata.normalize('NFKD', text)
    
    # Extract all Hebrew word pairs
    hebrew_pattern = r'\(([^)]+?)\s*–\s*([^)]+)\)'
    matches = re.findall(hebrew_pattern, text)
    
    hebrew_words = []
    for match in matches:
        word, meaning = match
        # Clean up the word and meaning
        word = word.strip()
        meaning = meaning.strip()
        hebrew_words.append({
            'word': word,
            'meaning': meaning
        })
    
    # Create Hebrew text by joining all words
    hebrew_text = ' '.join([word['word'] for word in hebrew_words]) if hebrew_words else ''
    
    # Remove all Hebrew annotations to get clean English text
    english_text = re.sub(r'\s*\([^)]*?\)', '', text).strip()
    
    return english_text, hebrew_text, hebrew_words

def process_tsv_file(filepath, author_id, category_id, book_title):
    """Process TSV file and return data ready for insertion"""
    try:
        # Read TSV file
        df = pd.read_csv(filepath, sep='\t', header=0, 
                        names=['Book', 'Chapter', 'Verse', 'Text', 'Page'], 
                        encoding='utf-8',
                        on_bad_lines='skip')
        
        # Group by book and chapter
        contents_data = []
        hebrew_words_data = []
        
        for _, row in df.iterrows():
            # Skip empty rows
            if pd.isna(row['Text']):
                continue
                
            chapter_num = int(row['Chapter']) if pd.notna(row['Chapter']) else 1
            verse_num = int(row['Verse']) if pd.notna(row['Verse']) else 1
            page_num = int(row['Page']) if pd.notna(row['Page']) else 1
            raw_text = str(row['Text'])
            
            # Parse the text
            english_text, hebrew_text, hebrew_words = parse_hebrew_text(raw_text)
            
            # Create content entry
            content_data = {
                'chapter_number': chapter_num,
                'verse_number': verse_num,
                'book_page_number': page_num,
                'english_text': english_text,
                'hebrew_text': hebrew_text,
                'raw_text': raw_text
            }
            contents_data.append(content_data)
            
            # Store Hebrew words with reference to this content
            for word_data in hebrew_words:
                hebrew_words_data.append({
                    'chapter': chapter_num,
                    'verse': verse_num,
                    'word': word_data['word'],
                    'meaning': word_data['meaning']
                })
        
        return contents_data, hebrew_words_data
        
    except Exception as e:
        raise Exception(f"Error processing file: {str(e)}")
    
def prettify(elem):
    """Return a pretty-printed XML string for the Element."""
    rough_string = ET.tostring(elem, 'utf-8')
    reparsed = minidom.parseString(rough_string)
    return reparsed.toprettyxml(indent="  ")

# Routes
@app.route('/')
def index():
    return redirect(url_for('setup'))

@app.route('/setup', methods=['GET', 'POST'])
def setup():
    if request.method == 'POST':
        # Initialize database tables
        try:
            db.create_all()
            flash('Database tables created successfully!', 'success')
        except Exception as e:
            flash(f'Error creating tables: {str(e)}', 'error')
        return redirect(url_for('setup'))
    
    # Check if tables exist
    tables_exist = False
    try:
        # Try to query author table
        db.session.query(Author).first()
        tables_exist = True
    except:
        pass
    
    return render_template('setup.html', tables_exist=tables_exist)

@app.route('/import', methods=['GET', 'POST'])
def import_data():
    if request.method == 'POST':
        # Get form data
        author_first_name = request.form.get('author_first_name', '').strip()
        author_last_name = request.form.get('author_last_name', '').strip()
        author_alias = request.form.get('author_alias', '').strip()
        category_title = request.form.get('category_title', '').strip()
        category_description = request.form.get('category_description', '').strip()
        book_title = request.form.get('book_title', '').strip()
        book_alias = request.form.get('book_alias', '').strip()
        book_description = request.form.get('book_description', '').strip()
        
        # Check if file was uploaded
        if 'file' not in request.files:
            flash('No file uploaded', 'error')
            return redirect(request.url)
        
        file = request.files['file']
        
        if file.filename == '':
            flash('No file selected', 'error')
            return redirect(request.url)
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            try:
                # Create or get author
                if author_first_name or author_last_name or author_alias:
                    author = Author.query.filter_by(
                        first_name=author_first_name,
                        last_name=author_last_name,
                        alias=author_alias
                    ).first()
                    
                    if not author:
                        author = Author(
                            first_name=author_first_name if author_first_name else None,
                            last_name=author_last_name if author_last_name else None,
                            alias=author_alias if author_alias else None
                        )
                        db.session.add(author)
                        db.session.commit()
                else:
                    author = None
                
                # Create or get category
                if category_title:
                    category = Category.query.filter_by(title=category_title).first()
                    if not category:
                        category = Category(
                            title=category_title,
                            description=category_description if category_description else None
                        )
                        db.session.add(category)
                        db.session.commit()
                else:
                    category = None
                
                # Create book
                book = Book.query.filter_by(title=book_title).first()
                if not book:
                    book = Book(
                        title=book_title,
                        alias=book_alias if book_alias else None,
                        description=book_description if book_description else None,
                        author_id=author.id if author else None,
                        category_id=category.id if category else None
                    )
                    db.session.add(book)
                    db.session.commit()
                else:
                    flash(f'Book "{book_title}" already exists. Adding new content to existing book.', 'warning')
                
                # Process TSV file
                contents_data, hebrew_words_data = process_tsv_file(
                    filepath, 
                    author.id if author else None,
                    category.id if category else None,
                    book_title
                )
                
                # Insert content and Hebrew words
                content_count = 0
                hebrew_word_count = 0
                
                for content_data in contents_data:
                    # Check if content already exists
                    existing_content = Content.query.filter_by(
                        book_id=book.id,
                        chapter_number=content_data['chapter_number'],
                        verse_number=content_data['verse_number']
                    ).first()
                    
                    if not existing_content:
                        content = Content(
                            book_id=book.id,
                            chapter_number=content_data['chapter_number'],
                            verse_number=content_data['verse_number'],
                            book_page_number=content_data['book_page_number'],
                            english_text=content_data['english_text'],
                            hebrew_text=content_data['hebrew_text']
                        )
                        db.session.add(content)
                        db.session.flush()  # Get the content ID
                        content_count += 1
                        
                        # Add Hebrew words for this content
                        content_hebrew_words = [
                            word for word in hebrew_words_data 
                            if word['chapter'] == content_data['chapter_number'] 
                            and word['verse'] == content_data['verse_number']
                        ]
                        
                        for word_data in content_hebrew_words:
                            hebrew_word = HebrewWord(
                                content_id=content.id,
                                word=word_data['word'],
                                meaning=word_data['meaning']
                            )
                            db.session.add(hebrew_word)
                            hebrew_word_count += 1
                
                db.session.commit()
                
                flash(f'Successfully imported {content_count} verses with {hebrew_word_count} Hebrew words!', 'success')
                
            except Exception as e:
                db.session.rollback()
                flash(f'Error importing data: {str(e)}', 'error')
                import traceback
                traceback.print_exc()
            finally:
                # Clean up uploaded file
                if os.path.exists(filepath):
                    os.remove(filepath)
        
        else:
            flash('Only TSV files are allowed', 'error')
        
        return redirect(url_for('import_data'))
    
    # Get existing authors and categories for dropdowns
    authors = Author.query.order_by(Author.last_name, Author.first_name).all()
    categories = Category.query.order_by(Category.title).all()
    books = Book.query.order_by(Book.title).all()
    
    return render_template('import.html', authors=authors, categories=categories, books=books)

# Maintenance Routes
@app.route('/maintain', methods=['GET', 'POST'])
def maintain():
    """Main page for maintaining all database tables"""
    return render_template('maintain.html')

# Author CRUD endpoints
@app.route('/api/maintain/authors', methods=['GET', 'POST'])
def api_authors_crud():
    if request.method == 'GET':
        authors = Author.query.order_by(Author.last_name, Author.first_name).all()
        return jsonify([{
            'id': a.id,
            'first_name': a.first_name,
            'last_name': a.last_name,
            'alias': a.alias,
            'created_at': a.created_at.isoformat() if a.created_at else None,
            'book_count': len(a.books)
        } for a in authors])
    
    elif request.method == 'POST':
        data = request.get_json()
        try:
            author = Author(
                first_name=data.get('first_name'),
                last_name=data.get('last_name'),
                alias=data.get('alias')
            )
            db.session.add(author)
            db.session.commit()
            return jsonify({
                'id': author.id,
                'message': 'Author created successfully'
            }), 201
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

@app.route('/api/maintain/authors/<int:author_id>', methods=['GET', 'PUT', 'DELETE'])
def api_author_crud(author_id):
    author = Author.query.get_or_404(author_id)
    
    if request.method == 'GET':
        return jsonify({
            'id': author.id,
            'first_name': author.first_name,
            'last_name': author.last_name,
            'alias': author.alias,
            'created_at': author.created_at.isoformat() if author.created_at else None,
            'books': [{
                'id': b.id,
                'title': b.title,
                'alias': b.alias
            } for b in author.books]
        })
    
    elif request.method == 'PUT':
        data = request.get_json()
        try:
            author.first_name = data.get('first_name', author.first_name)
            author.last_name = data.get('last_name', author.last_name)
            author.alias = data.get('alias', author.alias)
            db.session.commit()
            return jsonify({'message': 'Author updated successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400
    
    elif request.method == 'DELETE':
        try:
            # Check if author has books
            if author.books:
                return jsonify({
                    'error': 'Cannot delete author with associated books. Delete books first.'
                }), 400
            
            db.session.delete(author)
            db.session.commit()
            return jsonify({'message': 'Author deleted successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

# Category CRUD endpoints
@app.route('/api/maintain/categories', methods=['GET', 'POST'])
def api_categories_crud():
    if request.method == 'GET':
        categories = Category.query.order_by(Category.title).all()
        return jsonify([{
            'id': c.id,
            'title': c.title,
            'description': c.description,
            'created_at': c.created_at.isoformat() if c.created_at else None,
            'book_count': len(c.books)
        } for c in categories])
    
    elif request.method == 'POST':
        data = request.get_json()
        try:
            category = Category(
                title=data.get('title'),
                description=data.get('description')
            )
            db.session.add(category)
            db.session.commit()
            return jsonify({
                'id': category.id,
                'message': 'Category created successfully'
            }), 201
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

@app.route('/api/maintain/categories/<int:category_id>', methods=['GET', 'PUT', 'DELETE'])
def api_category_crud(category_id):
    category = Category.query.get_or_404(category_id)
    
    if request.method == 'GET':
        return jsonify({
            'id': category.id,
            'title': category.title,
            'description': category.description,
            'created_at': category.created_at.isoformat() if category.created_at else None,
            'books': [{
                'id': b.id,
                'title': b.title,
                'alias': b.alias
            } for b in category.books]
        })
    
    elif request.method == 'PUT':
        data = request.get_json()
        try:
            category.title = data.get('title', category.title)
            category.description = data.get('description', category.description)
            db.session.commit()
            return jsonify({'message': 'Category updated successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400
    
    elif request.method == 'DELETE':
        try:
            # Check if category has books
            if category.books:
                return jsonify({
                    'error': 'Cannot delete category with associated books. Update books first.'
                }), 400
            
            db.session.delete(category)
            db.session.commit()
            return jsonify({'message': 'Category deleted successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

# Book CRUD endpoints
@app.route('/api/maintain/books', methods=['GET', 'POST'])
def api_books_crud():
    if request.method == 'GET':
        books = Book.query.order_by(Book.title).all()
        return jsonify([{
            'id': b.id,
            'title': b.title,
            'alias': b.alias,
            'description': b.description,
            'page_count': b.page_count,
            'url': b.url,
            'author_id': b.author_id,
            'category_id': b.category_id,
            'author': {
                'id': b.author.id,
                'name': f"{b.author.first_name or ''} {b.author.last_name or ''}".strip()
            } if b.author else None,
            'category': {
                'id': b.category.id,
                'title': b.category.title
            } if b.category else None,
            'content_count': len(b.contents),
            'created_at': b.created_at.isoformat() if b.created_at else None
        } for b in books])
    
    elif request.method == 'POST':
        data = request.get_json()
        try:
            book = Book(
                title=data.get('title'),
                alias=data.get('alias'),
                description=data.get('description'),
                page_count=data.get('page_count'),
                url=data.get('url'),
                author_id=data.get('author_id'),
                category_id=data.get('category_id')
            )
            db.session.add(book)
            db.session.commit()
            return jsonify({
                'id': book.id,
                'message': 'Book created successfully'
            }), 201
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

@app.route('/api/maintain/books/<int:book_id>', methods=['GET', 'PUT', 'DELETE'])
def api_book_crud(book_id):
    book = Book.query.get_or_404(book_id)
    
    if request.method == 'GET':
        return jsonify({
            'id': book.id,
            'title': book.title,
            'alias': book.alias,
            'description': book.description,
            'page_count': book.page_count,
            'url': book.url,
            'author_id': book.author_id,
            'category_id': book.category_id,
            'created_at': book.created_at.isoformat() if book.created_at else None,
            'contents_count': len(book.contents),
            'chapters': get_book_chapters_summary(book_id)
        })
    
    elif request.method == 'PUT':
        data = request.get_json()
        try:
            book.title = data.get('title', book.title)
            book.alias = data.get('alias', book.alias)
            book.description = data.get('description', book.description)
            book.page_count = data.get('page_count', book.page_count)
            book.url = data.get('url', book.url)
            book.author_id = data.get('author_id', book.author_id)
            book.category_id = data.get('category_id', book.category_id)
            db.session.commit()
            return jsonify({'message': 'Book updated successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400
    
    elif request.method == 'DELETE':
        try:
            db.session.delete(book)
            db.session.commit()
            return jsonify({'message': 'Book deleted successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

def get_book_chapters_summary(book_id):
    """Get summary of chapters for a book"""
    chapters = db.session.query(
        Content.chapter_number,
        db.func.count(Content.id).label('verse_count')
    ).filter(Content.book_id == book_id
    ).group_by(Content.chapter_number
    ).order_by(Content.chapter_number).all()
    
    return [{'chapter': c[0], 'verse_count': c[1]} for c in chapters]

# Content (Verse) CRUD endpoints
@app.route('/api/maintain/contents', methods=['GET', 'POST'])
def api_contents_crud():
    if request.method == 'GET':
        book_id = request.args.get('book_id', type=int)
        chapter = request.args.get('chapter', type=int)
        
        query = Content.query
        
        if book_id:
            query = query.filter_by(book_id=book_id)
        if chapter:
            query = query.filter_by(chapter_number=chapter)
        
        contents = query.order_by(
            Content.book_id,
            Content.chapter_number,
            Content.verse_number
        ).limit(500).all()
        
        return jsonify([{
            'id': c.id,
            'book_id': c.book_id,
            'book_title': c.book.title if c.book else '',
            'chapter_number': c.chapter_number,
            'verse_number': c.verse_number,
            'book_page_number': c.book_page_number,
            'english_text': c.english_text,
            'hebrew_text': c.hebrew_text,
            'tag': c.tag,
            'created_at': c.created_at.isoformat() if c.created_at else None,
            'hebrew_word_count': len(c.hebrew_words)
        } for c in contents])
    
    elif request.method == 'POST':
        data = request.get_json()
        try:
            content = Content(
                book_id=data.get('book_id'),
                chapter_number=data.get('chapter_number'),
                verse_number=data.get('verse_number'),
                book_page_number=data.get('book_page_number'),
                english_text=data.get('english_text'),
                hebrew_text=data.get('hebrew_text'),
                tag=data.get('tag')
            )
            db.session.add(content)
            db.session.commit()
            return jsonify({
                'id': content.id,
                'message': 'Content created successfully'
            }), 201
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

@app.route('/api/maintain/contents/<int:content_id>', methods=['GET', 'PUT', 'DELETE'])
def api_content_crud(content_id):
    content = Content.query.get_or_404(content_id)
    
    if request.method == 'GET':
        return jsonify({
            'id': content.id,
            'book_id': content.book_id,
            'chapter_number': content.chapter_number,
            'verse_number': content.verse_number,
            'book_page_number': content.book_page_number,
            'english_text': content.english_text,
            'hebrew_text': content.hebrew_text,
            'tag': content.tag,
            'created_at': content.created_at.isoformat() if content.created_at else None,
            'hebrew_words': [{
                'id': hw.id,
                'word': hw.word,
                'meaning': hw.meaning,
                'root': hw.root,
                'strong_number': hw.strong_number,
                'part_of_speech': hw.part_of_speech
            } for hw in content.hebrew_words]
        })
    
    elif request.method == 'PUT':
        data = request.get_json()
        try:
            content.book_id = data.get('book_id', content.book_id)
            content.chapter_number = data.get('chapter_number', content.chapter_number)
            content.verse_number = data.get('verse_number', content.verse_number)
            content.book_page_number = data.get('book_page_number', content.book_page_number)
            content.english_text = data.get('english_text', content.english_text)
            content.hebrew_text = data.get('hebrew_text', content.hebrew_text)
            content.tag = data.get('tag', content.tag)
            db.session.commit()
            return jsonify({'message': 'Content updated successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400
    
    elif request.method == 'DELETE':
        try:
            db.session.delete(content)
            db.session.commit()
            return jsonify({'message': 'Content deleted successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

# HebrewWord CRUD endpoints
@app.route('/api/maintain/hebrew-words', methods=['GET', 'POST'])
def api_hebrew_words_crud():
    if request.method == 'GET':
        content_id = request.args.get('content_id', type=int)
        
        query = HebrewWord.query
        
        if content_id:
            query = query.filter_by(content_id=content_id)
        
        words = query.order_by(HebrewWord.word).limit(500).all()
        
        return jsonify([{
            'id': hw.id,
            'content_id': hw.content_id,
            'word': hw.word,
            'meaning': hw.meaning,
            'root': hw.root,
            'ancient_characters': hw.ancient_characters,
            'modern_characters': hw.modern_characters,
            'strong_number': hw.strong_number,
            'part_of_speech': hw.part_of_speech,
            'created_at': hw.created_at.isoformat() if hw.created_at else None,
            'verse_reference': f"{hw.content.book.title if hw.content and hw.content.book else 'Unknown'} {hw.content.chapter_number if hw.content else ''}:{hw.content.verse_number if hw.content else ''}" if hw.content else None
        } for hw in words])
    
    elif request.method == 'POST':
        data = request.get_json()
        try:
            word = HebrewWord(
                content_id=data.get('content_id'),
                word=data.get('word'),
                meaning=data.get('meaning'),
                root=data.get('root'),
                ancient_characters=data.get('ancient_characters'),
                modern_characters=data.get('modern_characters'),
                strong_number=data.get('strong_number'),
                part_of_speech=data.get('part_of_speech')
            )
            db.session.add(word)
            db.session.commit()
            return jsonify({
                'id': word.id,
                'message': 'Hebrew word created successfully'
            }), 201
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

@app.route('/api/maintain/hebrew-words/<int:word_id>', methods=['GET', 'PUT', 'DELETE'])
def api_hebrew_word_crud(word_id):
    word = HebrewWord.query.get_or_404(word_id)
    
    if request.method == 'GET':
        return jsonify({
            'id': word.id,
            'content_id': word.content_id,
            'word': word.word,
            'meaning': word.meaning,
            'root': word.root,
            'ancient_characters': word.ancient_characters,
            'modern_characters': word.modern_characters,
            'strong_number': word.strong_number,
            'part_of_speech': word.part_of_speech,
            'created_at': word.created_at.isoformat() if word.created_at else None
        })
    
    elif request.method == 'PUT':
        data = request.get_json()
        try:
            word.content_id = data.get('content_id', word.content_id)
            word.word = data.get('word', word.word)
            word.meaning = data.get('meaning', word.meaning)
            word.root = data.get('root', word.root)
            word.ancient_characters = data.get('ancient_characters', word.ancient_characters)
            word.modern_characters = data.get('modern_characters', word.modern_characters)
            word.strong_number = data.get('strong_number', word.strong_number)
            word.part_of_speech = data.get('part_of_speech', word.part_of_speech)
            db.session.commit()
            return jsonify({'message': 'Hebrew word updated successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400
    
    elif request.method == 'DELETE':
        try:
            db.session.delete(word)
            db.session.commit()
            return jsonify({'message': 'Hebrew word deleted successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

# Tag CRUD endpoints
@app.route('/api/maintain/tags', methods=['GET', 'POST'])
def api_tags_crud():
    if request.method == 'GET':
        tags = Tag.query.order_by(Tag.name).all()
        return jsonify([{
            'id': t.id,
            'name': t.name,
            'created_at': t.created_at.isoformat() if t.created_at else None
        } for t in tags])
    
    elif request.method == 'POST':
        data = request.get_json()
        try:
            tag = Tag(name=data.get('name'))
            db.session.add(tag)
            db.session.commit()
            return jsonify({
                'id': tag.id,
                'message': 'Tag created successfully'
            }), 201
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

@app.route('/api/maintain/tags/<int:tag_id>', methods=['GET', 'PUT', 'DELETE'])
def api_tag_crud(tag_id):
    tag = Tag.query.get_or_404(tag_id)
    
    if request.method == 'GET':
        return jsonify({
            'id': tag.id,
            'name': tag.name,
            'created_at': tag.created_at.isoformat() if tag.created_at else None
        })
    
    elif request.method == 'PUT':
        data = request.get_json()
        try:
            tag.name = data.get('name', tag.name)
            db.session.commit()
            return jsonify({'message': 'Tag updated successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400
    
    elif request.method == 'DELETE':
        try:
            db.session.delete(tag)
            db.session.commit()
            return jsonify({'message': 'Tag deleted successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

# Glossary CRUD endpoints
@app.route('/api/maintain/glossaries', methods=['GET', 'POST'])
def api_glossaries_crud():
    if request.method == 'GET':
        book_id = request.args.get('book_id', type=int)
        
        query = Glossary.query
        
        if book_id:
            query = query.filter_by(book_id=book_id)
        
        glossaries = query.order_by(Glossary.id).all()
        
        return jsonify([{
            'id': g.id,
            'book_id': g.book_id,
            'book_title': g.book.title if g.book else '',
            'text': g.text,
            'created_at': g.created_at.isoformat() if g.created_at else None
        } for g in glossaries])
    
    elif request.method == 'POST':
        data = request.get_json()
        try:
            glossary = Glossary(
                book_id=data.get('book_id'),
                text=data.get('text')
            )
            db.session.add(glossary)
            db.session.commit()
            return jsonify({
                'id': glossary.id,
                'message': 'Glossary entry created successfully'
            }), 201
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

@app.route('/api/maintain/glossaries/<int:glossary_id>', methods=['GET', 'PUT', 'DELETE'])
def api_glossary_crud(glossary_id):
    glossary = Glossary.query.get_or_404(glossary_id)
    
    if request.method == 'GET':
        return jsonify({
            'id': glossary.id,
            'book_id': glossary.book_id,
            'text': glossary.text,
            'created_at': glossary.created_at.isoformat() if glossary.created_at else None
        })
    
    elif request.method == 'PUT':
        data = request.get_json()
        try:
            glossary.book_id = data.get('book_id', glossary.book_id)
            glossary.text = data.get('text', glossary.text)
            db.session.commit()
            return jsonify({'message': 'Glossary entry updated successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400
    
    elif request.method == 'DELETE':
        try:
            db.session.delete(glossary)
            db.session.commit()
            return jsonify({'message': 'Glossary entry deleted successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'error': str(e)}), 400

# Utility endpoint for dropdowns
@app.route('/api/maintain/dropdown-data')
def api_dropdown_data():
    """Get all data needed for dropdowns"""
    authors = Author.query.order_by(Author.last_name, Author.first_name).all()
    categories = Category.query.order_by(Category.title).all()
    books = Book.query.order_by(Book.title).all()
    
    return jsonify({
        'authors': [{'id': a.id, 'name': f"{a.first_name or ''} {a.last_name or ''}".strip()} for a in authors],
        'categories': [{'id': c.id, 'title': c.title} for c in categories],
        'books': [{'id': b.id, 'title': b.title} for b in books]
    })

@app.route('/access')
def access():
    # Get filter parameters
    book_id = request.args.get('book_id', type=int)
    author_id = request.args.get('author_id', type=int)
    category_id = request.args.get('category_id', type=int)
    chapter_num = request.args.get('chapter_num', type=int)
    search_text = request.args.get('search', '')
    show_hebrew = request.args.get('show_hebrew', 'false') == 'true'
    
    # Base query
    query = Content.query.join(Book)
    
    # Apply filters
    if book_id:
        query = query.filter(Content.book_id == book_id)
    
    if author_id:
        query = query.filter(Book.author_id == author_id)
    
    if category_id:
        query = query.filter(Book.category_id == category_id)
    
    if chapter_num:
        query = query.filter(Content.chapter_number == chapter_num)
    
    if search_text:
        query = query.filter(
            (Content.english_text.ilike(f'%{search_text}%')) |
            (Content.hebrew_text.ilike(f'%{search_text}%'))
        )
    
    # Execute query
    contents = query.order_by(
        Book.title, 
        Content.chapter_number, 
        Content.verse_number
    ).limit(100).all()
    
    # Get filter options
    authors = Author.query.order_by(Author.last_name, Author.first_name).all()
    categories = Category.query.order_by(Category.title).all()
    books = Book.query.order_by(Book.title).all()
    
    return render_template('access.html', 
                         contents=contents, 
                         authors=authors, 
                         categories=categories, 
                         books=books,
                         selected_book=book_id,
                         selected_author=author_id,
                         selected_category=category_id,
                         selected_chapter=chapter_num,
                         search_text=search_text,
                         show_hebrew=show_hebrew)

# API Endpoints
@app.route('/api/authors', methods=['GET', 'POST'])
def api_authors():
    if request.method == 'POST':
        data = request.get_json()
        author = Author(
            first_name=data.get('first_name'),
            last_name=data.get('last_name'),
            alias=data.get('alias')
        )
        db.session.add(author)
        db.session.commit()
        return jsonify({'id': author.id, 'message': 'Author created'}), 201
    
    authors = Author.query.all()
    return jsonify([{
        'id': a.id,
        'first_name': a.first_name,
        'last_name': a.last_name,
        'alias': a.alias
    } for a in authors])

@app.route('/api/categories', methods=['GET', 'POST'])
def api_categories():
    if request.method == 'POST':
        data = request.get_json()
        category = Category(
            title=data.get('title'),
            description=data.get('description')
        )
        db.session.add(category)
        db.session.commit()
        return jsonify({'id': category.id, 'message': 'Category created'}), 201
    
    categories = Category.query.all()
    return jsonify([{
        'id': c.id,
        'title': c.title,
        'description': c.description
    } for c in categories])

@app.route('/api/books', methods=['GET', 'POST'])
def api_books():
    if request.method == 'POST':
        data = request.get_json()
        book = Book(
            title=data.get('title'),
            alias=data.get('alias'),
            description=data.get('description'),
            author_id=data.get('author_id'),
            category_id=data.get('category_id')
        )
        db.session.add(book)
        db.session.commit()
        return jsonify({'id': book.id, 'message': 'Book created'}), 201
    
    books = Book.query.all()
    return jsonify([{
        'id': b.id,
        'title': b.title,
        'alias': b.alias,
        'author': f"{b.author.first_name} {b.author.last_name}" if b.author else None,
        'category': b.category.title if b.category else None,
        'content_count': len(b.contents)
    } for b in books])

@app.route('/api/books/<int:book_id>/contents')
def api_book_contents(book_id):
    contents = Content.query.filter_by(book_id=book_id).order_by(
        Content.chapter_number, Content.verse_number
    ).all()
    
    return jsonify([{
        'id': c.id,
        'chapter': c.chapter_number,
        'verse': c.verse_number,
        'english_text': c.english_text,
        'hebrew_text': c.hebrew_text,
        'hebrew_words': [{
            'word': hw.word,
            'meaning': hw.meaning
        } for hw in c.hebrew_words]
    } for c in contents])

@app.route('/api/test-parse', methods=['POST'])
def test_parse():
    """Test endpoint for parsing text"""
    data = request.get_json()
    text = data.get('text', '')
    
    english_text, hebrew_text, hebrew_words = parse_hebrew_text(text)
    
    return jsonify({
        'english_text': english_text,
        'hebrew_text': hebrew_text,
        'hebrew_words': hebrew_words,
        'original_text': text
    })

@app.route('/api/search/xml', methods=['GET'])
def api_search_xml():
    """Search for word occurrence and return XML response"""
    search_word = request.args.get('word', '').strip()
    search_type = request.args.get('type', 'all')  # 'all', 'english', 'hebrew', 'meaning'
    max_results = request.args.get('max', 100, type=int)
    
    if not search_word:
        return create_error_xml("Search word is required"), 400
    
    try:
        # Create root element
        root = ET.Element("searchResults")
        root.set("word", search_word)
        root.set("type", search_type)
        root.set("maxResults", str(max_results))
        root.set("timestamp", datetime.utcnow().isoformat())
        
        # Initialize counters
        total_occurrences = 0
        verse_count = 0
        word_count = 0
        
        # Search based on type
        if search_type in ['all', 'english']:
            # Search in English text
            english_contents = Content.query.filter(
                Content.english_text.ilike(f'%{search_word}%')
            ).limit(max_results).all()
            
            english_element = ET.SubElement(root, "englishMatches")
            english_element.set("count", str(len(english_contents)))
            
            for content in english_contents:
                total_occurrences += 1
                verse_count += 1
                
                verse_elem = ET.SubElement(english_element, "verse")
                verse_elem.set("id", str(content.id))
                verse_elem.set("bookId", str(content.book_id))
                verse_elem.set("bookTitle", content.book.title if content.book else "")
                verse_elem.set("chapter", str(content.chapter_number))
                verse_elem.set("verse", str(content.verse_number))
                
                # Add context
                context_elem = ET.SubElement(verse_elem, "context")
                context_elem.text = content.english_text
                
                # Add book info
                if content.book:
                    book_elem = ET.SubElement(verse_elem, "bookInfo")
                    book_elem.set("title", content.book.title)
                    if content.book.author:
                        book_elem.set("author", 
                                     f"{content.book.author.first_name or ''} {content.book.author.last_name or ''}".strip())
                    if content.book.category:
                        book_elem.set("category", content.book.category.title)
        
        if search_type in ['all', 'hebrew']:
            # Search in Hebrew text
            hebrew_contents = Content.query.filter(
                Content.hebrew_text.ilike(f'%{search_word}%')
            ).limit(max_results).all()
            
            hebrew_element = ET.SubElement(root, "hebrewMatches")
            hebrew_element.set("count", str(len(hebrew_contents)))
            
            for content in hebrew_contents:
                total_occurrences += 1
                verse_count += 1
                
                verse_elem = ET.SubElement(hebrew_element, "verse")
                verse_elem.set("id", str(content.id))
                verse_elem.set("bookId", str(content.book_id))
                verse_elem.set("bookTitle", content.book.title if content.book else "")
                verse_elem.set("chapter", str(content.chapter_number))
                verse_elem.set("verse", str(content.verse_number))
                verse_elem.set("hebrewText", content.hebrew_text or "")
                
                # Add English translation
                translation_elem = ET.SubElement(verse_elem, "englishTranslation")
                translation_elem.text = content.english_text
        
        if search_type in ['all', 'meaning']:
            # Search in Hebrew word meanings
            hebrew_words = HebrewWord.query.filter(
                HebrewWord.meaning.ilike(f'%{search_word}%')
            ).limit(max_results).all()
            
            meaning_element = ET.SubElement(root, "meaningMatches")
            meaning_element.set("count", str(len(hebrew_words)))
            
            for hw in hebrew_words:
                total_occurrences += 1
                word_count += 1
                
                word_elem = ET.SubElement(meaning_element, "hebrewWord")
                word_elem.set("id", str(hw.id))
                word_elem.set("word", hw.word)
                word_elem.set("meaning", hw.meaning or "")
                word_elem.set("root", hw.root or "")
                word_elem.set("partOfSpeech", hw.part_of_speech or "")
                
                # Add context if available
                if hw.content:
                    context_elem = ET.SubElement(word_elem, "verseContext")
                    context_elem.set("bookTitle", hw.content.book.title if hw.content.book else "")
                    context_elem.set("chapter", str(hw.content.chapter_number))
                    context_elem.set("verse", str(hw.content.verse_number))
                    context_elem.set("englishText", hw.content.english_text)
        
        # Add search in word field specifically
        if search_type in ['all', 'hebrew_word']:
            # Search in Hebrew word field
            hebrew_word_matches = HebrewWord.query.filter(
                HebrewWord.word.ilike(f'%{search_word}%')
            ).limit(max_results).all()
            
            word_element = ET.SubElement(root, "hebrewWordMatches")
            word_element.set("count", str(len(hebrew_word_matches)))
            
            for hw in hebrew_word_matches:
                total_occurrences += 1
                word_count += 1
                
                word_elem = ET.SubElement(word_element, "hebrewWord")
                word_elem.set("id", str(hw.id))
                word_elem.set("word", hw.word)
                word_elem.set("meaning", hw.meaning or "")
                word_elem.set("strongNumber", str(hw.strong_number) if hw.strong_number else "")
                
                if hw.content:
                    context_elem = ET.SubElement(word_elem, "context")
                    context_elem.set("book", hw.content.book.title if hw.content.book else "")
                    context_elem.set("chapter", str(hw.content.chapter_number))
                    context_elem.set("verse", str(hw.content.verse_number))
        
        # Add summary statistics
        summary = ET.SubElement(root, "summary")
        summary.set("totalOccurrences", str(total_occurrences))
        summary.set("verseCount", str(verse_count))
        summary.set("wordCount", str(word_count))
        
        # Return XML response
        response = prettify(root)
        return response, 200, {'Content-Type': 'application/xml'}
        
    except Exception as e:
        return create_error_xml(f"Search error: {str(e)}"), 500
    
def create_error_xml(message):
    """Create error XML response"""
    root = ET.Element("error")
    root.set("timestamp", datetime.utcnow().isoformat())
    message_elem = ET.SubElement(root, "message")
    message_elem.text = message
    return prettify(root)

@app.route('/api/search/advanced', methods=['GET'])
def api_search_advanced():
    """Advanced search with multiple parameters"""
    # Get parameters
    word = request.args.get('word', '').strip()
    book_id = request.args.get('book_id', type=int)
    author_id = request.args.get('author_id', type=int)
    category_id = request.args.get('category_id', type=int)
    chapter = request.args.get('chapter', type=int)
    verse = request.args.get('verse', type=int)
    search_fields = request.args.get('fields', 'english,hebrew,meaning').split(',')
    format_type = request.args.get('format', 'xml')  # 'xml' or 'json'
    
    if not word:
        if format_type == 'xml':
            return create_error_xml("Search word is required"), 400
        else:
            return jsonify({'error': 'Search word is required'}), 400
    
    try:
        # Start building query
        query = db.session.query(Content, HebrewWord).outerjoin(
            HebrewWord, Content.id == HebrewWord.content_id
        ).join(Book).join(Author, Book.author_id == Author.id, isouter=True).join(
            Category, Book.category_id == Category.id, isouter=True
        )
        
        # Apply filters
        conditions = []
        
        # Search in different fields
        field_conditions = []
        if 'english' in search_fields:
            field_conditions.append(Content.english_text.ilike(f'%{word}%'))
        if 'hebrew' in search_fields:
            field_conditions.append(Content.hebrew_text.ilike(f'%{word}%'))
        if 'meaning' in search_fields:
            field_conditions.append(HebrewWord.meaning.ilike(f'%{word}%'))
        if 'hebrew_word' in search_fields:
            field_conditions.append(HebrewWord.word.ilike(f'%{word}%'))
        
        if field_conditions:
            conditions.append(db.or_(*field_conditions))
        
        # Additional filters
        if book_id:
            conditions.append(Content.book_id == book_id)
        if author_id:
            conditions.append(Book.author_id == author_id)
        if category_id:
            conditions.append(Book.category_id == category_id)
        if chapter:
            conditions.append(Content.chapter_number == chapter)
        if verse:
            conditions.append(Content.verse_number == verse)
        
        # Apply all conditions
        if conditions:
            query = query.filter(db.and_(*conditions))
        
        # Execute query
        results = query.limit(100).all()
        
        if format_type == 'xml':
            return create_advanced_xml_results(results, word, request.args)
        else:
            return create_advanced_json_results(results, word, request.args)
            
    except Exception as e:
        if format_type == 'xml':
            return create_error_xml(f"Advanced search error: {str(e)}"), 500
        else:
            return jsonify({'error': str(e)}), 500

def create_advanced_xml_results(results, search_word, params):
    """Create XML response for advanced search"""
    root = ET.Element("advancedSearchResults")
    root.set("searchWord", search_word)
    root.set("timestamp", datetime.utcnow().isoformat())
    
    # Add search parameters
    params_elem = ET.SubElement(root, "searchParameters")
    for key, value in params.items():
        if value:
            param_elem = ET.SubElement(params_elem, "parameter")
            param_elem.set("name", key)
            param_elem.text = str(value)
    
    # Organize results by content
    content_map = {}
    for content, hebrew_word in results:
        if content.id not in content_map:
            content_map[content.id] = {
                'content': content,
                'hebrew_words': []
            }
        if hebrew_word:
            content_map[content.id]['hebrew_words'].append(hebrew_word)
    
    # Create results element
    results_elem = ET.SubElement(root, "results")
    results_elem.set("count", str(len(content_map)))
    
    for content_id, data in content_map.items():
        content = data['content']
        hebrew_words = data['hebrew_words']
        
        result_elem = ET.SubElement(results_elem, "result")
        
        # Verse information
        verse_elem = ET.SubElement(result_elem, "verse")
        verse_elem.set("id", str(content.id))
        verse_elem.set("bookId", str(content.book_id))
        
        if content.book:
            verse_elem.set("bookTitle", content.book.title)
            if content.book.author:
                verse_elem.set("author", 
                             f"{content.book.author.first_name or ''} {content.book.author.last_name or ''}".strip())
        
        verse_elem.set("chapter", str(content.chapter_number))
        verse_elem.set("verse", str(content.verse_number))
        verse_elem.set("page", str(content.book_page_number) if content.book_page_number else "")
        
        # Texts
        english_elem = ET.SubElement(verse_elem, "englishText")
        english_elem.text = content.english_text
        
        if content.hebrew_text:
            hebrew_elem = ET.SubElement(verse_elem, "hebrewText")
            hebrew_elem.text = content.hebrew_text
        
        # Hebrew words
        if hebrew_words:
            words_elem = ET.SubElement(verse_elem, "hebrewWords")
            words_elem.set("count", str(len(hebrew_words)))
            
            for hw in hebrew_words:
                word_elem = ET.SubElement(words_elem, "word")
                word_elem.set("id", str(hw.id))
                word_elem.set("text", hw.word)
                word_elem.set("meaning", hw.meaning or "")
                word_elem.set("root", hw.root or "")
                word_elem.set("strongNumber", str(hw.strong_number) if hw.strong_number else "")
    
    return prettify(root), 200, {'Content-Type': 'application/xml'}

def create_advanced_json_results(results, search_word, params):
    """Create JSON response for advanced search"""
    # Organize results
    content_map = {}
    for content, hebrew_word in results:
        if content.id not in content_map:
            content_map[content.id] = {
                'content': {
                    'id': content.id,
                    'book_id': content.book_id,
                    'book_title': content.book.title if content.book else '',
                    'author': f"{content.book.author.first_name or ''} {content.book.author.last_name or ''}".strip() if content.book and content.book.author else '',
                    'chapter': content.chapter_number,
                    'verse': content.verse_number,
                    'page': content.book_page_number,
                    'english_text': content.english_text,
                    'hebrew_text': content.hebrew_text
                },
                'hebrew_words': []
            }
        if hebrew_word:
            content_map[content.id]['hebrew_words'].append({
                'id': hebrew_word.id,
                'word': hebrew_word.word,
                'meaning': hebrew_word.meaning,
                'root': hebrew_word.root,
                'strong_number': hebrew_word.strong_number
            })
    
    response = {
        'search_word': search_word,
        'timestamp': datetime.utcnow().isoformat(),
        'parameters': params,
        'results': list(content_map.values()),
        'total_results': len(content_map)
    }
    
    return jsonify(response)

@app.route('/api-demo')
def api_demo():
    """API demo page"""
    books = Book.query.order_by(Book.title).all()
    authors = Author.query.order_by(Author.last_name, Author.first_name).all()
    return render_template('api_demo.html', books=books, authors=authors)

if __name__ == '__main__':
    # Create upload folder if it doesn't exist
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    # Create database tables if they don't exist
    with app.app_context():
        db.create_all()
    
    app.run(debug=True, host='0.0.0.0', port=5000)