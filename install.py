#!/usr/bin/env python3
import os
import sys
import subprocess

def run_command(command):
    """Run a shell command and return output"""
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Error: {result.stderr}")
            return False
        return True
    except Exception as e:
        print(f"Exception: {e}")
        return False

def main():
    print("=== YadaYah Book App Installation ===\n")
    
    # 1. Check if Python is installed
    print("1. Checking Python installation...")
    if not run_command("python --version"):
        print("Python is not installed. Please install Python 3.8+")
        sys.exit(1)
    
    # 2. Create virtual environment
    print("\n2. Creating virtual environment...")
    if not os.path.exists("venv"):
        if run_command("python3.9 -m venv venv"):
            print("Virtual environment created.")
        else:
            print("Failed to create virtual environment.")
            sys.exit(1)
    else:
        print("Virtual environment already exists.")
    
    # 3. Install requirements
    print("\n3. Installing requirements...")
    
    # Determine the correct pip command
    if os.name == 'nt':  # Windows
        pip_cmd = "venv\\Scripts\\pip"
        python_cmd = "venv\\Scripts\\python"
    else:  # Unix/Linux/Mac
        pip_cmd = "venv/bin/pip"
        python_cmd = "venv/bin/python"
    
    if run_command(f"{pip_cmd} install -r requirements.txt"):
        print("Requirements installed successfully.")
    else:
        print("Failed to install requirements.")
        sys.exit(1)
    
    # 4. Create .env file if it doesn't exist
    print("\n4. Setting up environment variables...")
    if not os.path.exists(".env"):
        with open(".env", "w") as f:
            f.write("""# Database Configuration
DB_HOST=localhost
DB_PORT=5432
DB_NAME=yadayah_book
DB_USER=postgres
DB_PASSWORD=Admin123

# Flask Configuration
SECRET_KEY=your-secret-key-here-change-in-production
""")
        print(".env file created. Please update with your database credentials.")
    else:
        print(".env file already exists.")
    
    # 5. Create uploads directory
    print("\n5. Creating uploads directory...")
    if not os.path.exists("uploads"):
        os.makedirs("uploads")
        print("Uploads directory created.")
    else:
        print("Uploads directory already exists.")
    
    print("\n=== Installation Complete ===")
    print("\nNext steps:")
    print("1. Update the .env file with your PostgreSQL credentials")
    print("2. Run the database schema script: psql -U postgres -d yadayah_book -f book_schema.sql")
    print("3. Activate the virtual environment:")
    print("   - Windows: venv\\Scripts\\activate")
    print("   - Unix/Mac: source venv/bin/activate")
    print("4. Run the app: python3.9 app.py")
    print("5. Open browser and go to: http://localhost:5000")

if __name__ == "__main__":
    main()