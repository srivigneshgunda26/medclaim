import os
import sys
from dotenv import load_dotenv
import google.generativeai as genai

def test_gemini_connection():
    load_dotenv()
    
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key or api_key == "YOUR_GEMINI_API_KEY_HERE":
        print("[WARNING] GEMINI_API_KEY is not configured in .env file.")
        print("Please edit .env and replace YOUR_GEMINI_API_KEY_HERE with a real key.")
        return False
        
    print(f"Configuring Gemini with API Key: {api_key[:6]}...{api_key[-4:] if len(api_key) > 4 else ''}")
    genai.configure(api_key=api_key)
    
    preferred_models = ['gemini-2.5-flash', 'gemini-2.0-flash', 'gemini-1.5-flash', 'gemini-pro-latest']
    for pm in preferred_models:
        try:
            print(f"Trying model: {pm}...")
            model = genai.GenerativeModel(pm)
            response = model.generate_content("Respond with 'OK' if you can hear me.")
            if response.text:
                print(f"[SUCCESS] Gemini API is fully operational using model: {pm}!")
                print(f"Response from Gemini: {response.text.strip()}")
                return True
        except Exception as e:
            print(f"[INFO] Model {pm} not available or quota limit hit: {e}")
    
    print("[ERROR] Failed to connect to any preferred Gemini API model.")
    return False

if __name__ == "__main__":
    test_gemini_connection()
