
import argparse
import os
import sys
import json
import re
import time
import requests
from pypdf import PdfReader
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.colors import HexColor


# LLM Configuration
API_KEY = "AIzaSyBqO1hUyTGwKsF-qTqO0PuZIinTd0afxe8"
MODEL_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-09-2025:generateContent"


def extract_text_from_pdf(pdf_path):
    """
    Extract text from a PDF file.
    
    Args:
        pdf_path (str): Path to the PDF file
        
    Returns:
        str: Extracted text with cleaned up excessive newlines and spaces
        
    Raises:
        FileNotFoundError: If the PDF file doesn't exist
    """
    try:
        reader = PdfReader(pdf_path)
        text_parts = []
        
        for page in reader.pages:
            text = page.extract_text()
            if text:
                text_parts.append(text)
        
        # Combine all pages and clean up excessive newlines and spaces
        full_text = "\n".join(text_parts)
        # Replace multiple newlines with single newline
        full_text = re.sub(r'\n{3,}', '\n\n', full_text)
        # Replace multiple spaces with single space
        full_text = re.sub(r' {2,}', ' ', full_text)
        
        return full_text.strip()
    
    except FileNotFoundError:
        print(f"Error: PDF file not found at '{pdf_path}'", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error extracting text from PDF: {str(e)}", file=sys.stderr)
        sys.exit(1)


def call_llm_api(prompt, system_prompt=None, max_retries=3):
    """
    Make API call to LLM with exponential backoff retry logic.
    
    Args:
        prompt (str): The user prompt
        system_prompt (str, optional): System prompt/instructions
        max_retries (int): Maximum number of retry attempts
        
    Returns:
        str: LLM response text
    """
    if API_KEY == "YOUR_API_KEY":
        print("Error: Please set your API_KEY in the script.", file=sys.stderr)
        sys.exit(1)
    
    # Combine system prompt and user prompt
    full_prompt = prompt
    if system_prompt:
        full_prompt = f"{system_prompt}\n\n{prompt}"
    
    headers = {
        "Content-Type": "application/json",
    }
    
    payload = {
        "contents": [{
            "parts": [{
                "text": full_prompt
            }]
        }]
    }
    
    url = f"{MODEL_ENDPOINT}?key={API_KEY}"
    
    for attempt in range(max_retries):
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=60)
            response.raise_for_status()
            
            result = response.json()
            
            # Extract text from Gemini API response
            if "candidates" in result and len(result["candidates"]) > 0:
                if "content" in result["candidates"][0]:
                    parts = result["candidates"][0]["content"].get("parts", [])
                    if parts and "text" in parts[0]:
                        return parts[0]["text"]
            
            raise ValueError("Unexpected API response format")
            
        except requests.exceptions.RequestException as e:
            if attempt < max_retries - 1:
                wait_time = (2 ** attempt)  # Exponential backoff: 1s, 2s, 4s
                print(f"API call failed, retrying in {wait_time} seconds...", file=sys.stderr)
                time.sleep(wait_time)
            else:
                print(f"Error: Failed to call LLM API after {max_retries} attempts: {str(e)}", file=sys.stderr)
                sys.exit(1)
        except (KeyError, ValueError) as e:
            print(f"Error: Failed to parse LLM response: {str(e)}", file=sys.stderr)
            if attempt < max_retries - 1:
                wait_time = (2 ** attempt)
                time.sleep(wait_time)
            else:
                sys.exit(1)
    
    return None


def extract_pdf_format_info(pdf_path):
    """
    Extract formatting information from the original PDF to maintain similar style.
    
    Args:
        pdf_path (str): Path to the original PDF resume
        
    Returns:
        dict: Formatting information (margins, font sizes, etc.)
    """
    try:
        reader = PdfReader(pdf_path)
        # Try to extract page dimensions
        if len(reader.pages) > 0:
            page = reader.pages[0]
            mediabox = page.mediabox
            width = float(mediabox.width)
            height = float(mediabox.height)
            
            # Determine page size (letter or A4)
            if abs(width - 612) < 10 and abs(height - 792) < 10:  # Letter size
                page_size = letter
            elif abs(width - 595) < 10 and abs(height - 842) < 10:  # A4 size
                page_size = A4
            else:
                page_size = letter  # Default to letter
            
            return {
                'page_size': page_size,
                'margins': (0.75 * inch, 0.75 * inch),  # Standard resume margins
                'font_name': 'Helvetica',  # Default professional font
                'heading_size': 14,
                'body_size': 11,
                'line_spacing': 1.2
            }
    except Exception:
        pass
    
    # Default formatting if extraction fails
    return {
        'page_size': letter,
        'margins': (0.75 * inch, 0.75 * inch),
        'font_name': 'Helvetica',
        'heading_size': 14,
        'body_size': 11,
        'line_spacing': 1.2
    }


def markdown_to_pdf(markdown_text, output_path, format_info):
    """
    Convert markdown resume to PDF with professional formatting.
    
    Args:
        markdown_text (str): Markdown formatted resume text
        output_path (str): Path to save the PDF
        format_info (dict): Formatting information from original PDF
    """
    # Create PDF document
    doc = SimpleDocTemplate(
        output_path,
        pagesize=format_info['page_size'],
        leftMargin=format_info['margins'][0],
        rightMargin=format_info['margins'][0],
        topMargin=format_info['margins'][1],
        bottomMargin=format_info['margins'][1]
    )
    
    # Create styles
    styles = getSampleStyleSheet()
    
    # Custom styles for resume
    heading_style = ParagraphStyle(
        'ResumeHeading',
        parent=styles['Heading1'],
        fontSize=format_info['heading_size'],
        fontName=format_info['font_name'],
        textColor=HexColor('#000000'),
        spaceAfter=6,
        spaceBefore=12,
        leading=format_info['heading_size'] * 1.2
    )
    
    body_style = ParagraphStyle(
        'ResumeBody',
        parent=styles['Normal'],
        fontSize=format_info['body_size'],
        fontName=format_info['font_name'],
        textColor=HexColor('#000000'),
        spaceAfter=6,
        leading=format_info['body_size'] * format_info['line_spacing'],
        alignment=TA_LEFT
    )
    
    subheading_style = ParagraphStyle(
        'ResumeSubheading',
        parent=styles['Heading2'],
        fontSize=format_info['body_size'] + 1,
        fontName=format_info['font_name'],
        textColor=HexColor('#000000'),
        spaceAfter=4,
        spaceBefore=8,
        leading=(format_info['body_size'] + 1) * 1.2
    )
    
    # Build PDF content
    story = []
    lines = markdown_text.split('\n')
    
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        
        if not line:
            story.append(Spacer(1, 6))
            i += 1
            continue
        
        # Check for markdown headings
        if line.startswith('# '):
            # H1 - Main heading
            text = line[2:].strip()
            story.append(Paragraph(text, heading_style))
            story.append(Spacer(1, 6))
        elif line.startswith('## '):
            # H2 - Section heading
            text = line[3:].strip()
            story.append(Spacer(1, 8))
            story.append(Paragraph(text, subheading_style))
            story.append(Spacer(1, 4))
        elif line.startswith('### '):
            # H3 - Subsection heading
            text = line[4:].strip()
            story.append(Paragraph(f"<b>{text}</b>", body_style))
            story.append(Spacer(1, 4))
        elif line.startswith('- ') or line.startswith('* '):
            # Bullet point
            text = line[2:].strip()
            story.append(Paragraph(f"• {text}", body_style))
        elif line.startswith('**') and line.endswith('**'):
            # Bold text
            text = line[2:-2].strip()
            story.append(Paragraph(f"<b>{text}</b>", body_style))
        else:
            # Regular paragraph
            # Escape HTML special characters
            text = line.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            story.append(Paragraph(text, body_style))
        
        i += 1
    
    # Build PDF
    doc.build(story)


def analyze_and_optimize(resume_text, jd_text, original_pdf_path):
    """
    Analyze resume-JD compatibility and generate optimized resume.
    
    Args:
        resume_text (str): Original resume text
        jd_text (str): Job description text
        original_pdf_path (str): Path to original PDF for format preservation
    """
    # Step 1: Compatibility Analysis
    print("\n" + "="*60)
    print("STEP 1: Analyzing Resume-JD Compatibility...")
    print("="*60 + "\n")
    
    analysis_system_prompt = """You are an expert resume analyst. Analyze the provided resume against the job description and generate a structured JSON report.

Focus on:
- Quantifying achievements and results
- Required skills mentioned in the JD
- Missing keywords and experiences
- Overall compatibility score (0-100)

Output ONLY valid JSON in this exact format:
{
  "match_score": <number 0-100>,
  "summary": "<concise paragraph summary of key strengths and weaknesses>",
  "gaps": [
    "<specific gap 1>",
    "<specific gap 2>"
  ]
}

Do not include any text before or after the JSON."""
    
    analysis_prompt = f"""Resume:
{resume_text}

Job Description:
{jd_text}

Analyze the compatibility and provide the JSON report."""
    
    analysis_response = call_llm_api(analysis_prompt, analysis_system_prompt)
    
    # Parse and display the analysis
    try:
        # Try to extract JSON from the response (in case there's extra text)
        json_match = re.search(r'\{.*\}', analysis_response, re.DOTALL)
        if json_match:
            analysis_json = json.loads(json_match.group())
        else:
            analysis_json = json.loads(analysis_response)
        
        print("COMPATIBILITY ANALYSIS REPORT")
        print("-" * 60)
        print(f"Match Score: {analysis_json.get('match_score', 'N/A')}/100")
        print(f"\nSummary:\n{analysis_json.get('summary', 'N/A')}")
        print(f"\nIdentified Gaps:")
        for i, gap in enumerate(analysis_json.get('gaps', []), 1):
            print(f"  {i}. {gap}")
        print("-" * 60)
        
    except json.JSONDecodeError as e:
        print("Warning: Could not parse analysis JSON. Raw response:")
        print(analysis_response)
        print(f"\nJSON Error: {str(e)}")
    
    # Step 2: Generate Optimized Resume
    print("\n" + "="*60)
    print("STEP 2: Generating Optimized Resume...")
    print("="*60 + "\n")
    
    optimization_system_prompt = """You are a Professional ATS Resume Writer. Your task is to completely rewrite the resume content to maximize compatibility with the job description.

Guidelines:
- Use the job description as the target and the original resume as the source
- Completely rewrite the resume content (excluding layout/styling instructions)
- Address all identified gaps from the analysis
- Integrate JD keywords naturally throughout
- Use strong action verbs
- Quantify every possible achievement with specific numbers, percentages, or metrics
- Tailor content specifically for the job description
- Maintain professional tone and accuracy

Output Format: Clean, easily readable Markdown document with necessary headings:
- Summary (or Professional Summary)
- Experience (with detailed, quantified bullet points)
- Education
- Skills
- Any other relevant sections

Do not include any meta-commentary or explanations, just the optimized resume in Markdown format."""
    
    optimization_prompt = f"""Original Resume:
{resume_text}

Job Description:
{jd_text}

Compatibility Analysis:
{analysis_response}

Generate the optimized resume in Markdown format."""
    
    optimized_resume = call_llm_api(optimization_prompt, optimization_system_prompt)
    
    # Extract formatting info from original PDF
    print("Extracting formatting from original resume...")
    format_info = extract_pdf_format_info(original_pdf_path)
    
    # Save as PDF with original format
    output_file = "optimized_resume.pdf"
    try:
        print("Generating PDF with original resume format...")
        markdown_to_pdf(optimized_resume, output_file, format_info)
        print(f"✓ Optimized resume saved to: {os.path.abspath(output_file)}")
    except Exception as e:
        print(f"Error saving optimized resume: {str(e)}", file=sys.stderr)
        # Fallback to markdown if PDF generation fails
        try:
            md_file = "optimized_resume.md"
            with open(md_file, 'w', encoding='utf-8') as f:
                f.write(optimized_resume)
            print(f"✓ Saved as Markdown instead: {os.path.abspath(md_file)}")
        except Exception as e2:
            print(f"Error saving markdown: {str(e2)}", file=sys.stderr)
            sys.exit(1)


def interactive_qna(resume_text):
    """
    Interactive Q&A mode over the resume content (RAG).
    
    Args:
        resume_text (str): Original resume text
    """
    print("\n" + "="*60)
    print("Q&A MODE: Ask questions about the resume")
    print("Type 'exit' or 'quit' to exit")
    print("="*60 + "\n")
    
    qna_system_prompt = """You are a helpful assistant that answers questions about a resume. 
Answer questions based ONLY on the provided resume content. 
Be concise and accurate. If information is not in the resume, say so."""
    
    while True:
        try:
            question = input("Q&A > ").strip()
            
            if question.lower() in ['exit', 'quit']:
                print("Exiting Q&A mode...")
                break
            
            if not question:
                continue
            
            qna_prompt = f"""Resume Content:
{resume_text}

Question: {question}

Answer based only on the resume content provided above."""
            
            answer = call_llm_api(qna_prompt, qna_system_prompt)
            print(f"\nAnswer: {answer}\n")
            
        except KeyboardInterrupt:
            print("\n\nExiting Q&A mode...")
            break
        except Exception as e:
            print(f"Error: {str(e)}", file=sys.stderr)


def main():
    """Main execution flow."""
    # Parse CLI arguments
    parser = argparse.ArgumentParser(
        description="JD-Aware Resume Optimizer - Analyze and optimize resumes for job descriptions"
    )
    parser.add_argument(
        "--resume_path",
        type=str,
        required=True,
        help="Path to the input PDF file (the resume)"
    )
    parser.add_argument(
        "--jd_path",
        type=str,
        required=True,
        help="Path to the input text or markdown file (the job description)"
    )
    
    args = parser.parse_args()
    
    # Validate file paths
    if not os.path.exists(args.resume_path):
        print(f"Error: Resume file not found: {args.resume_path}", file=sys.stderr)
        sys.exit(1)
    
    if not os.path.exists(args.jd_path):
        print(f"Error: Job description file not found: {args.jd_path}", file=sys.stderr)
        sys.exit(1)
    
    # Extract resume text
    print("Extracting text from resume PDF...")
    resume_text = extract_text_from_pdf(args.resume_path)
    print(f"✓ Extracted {len(resume_text)} characters from resume\n")
    
    # Load JD text
    print("Loading job description...")
    try:
        with open(args.jd_path, 'r', encoding='utf-8') as f:
            jd_text = f.read()
        print(f"✓ Loaded {len(jd_text)} characters from job description\n")
    except Exception as e:
        print(f"Error loading job description: {str(e)}", file=sys.stderr)
        sys.exit(1)
    
    # Analyze and optimize
    analyze_and_optimize(resume_text, jd_text, args.resume_path)
    
    # Prompt for Q&A mode
    print("\n" + "="*60)
    try:
        qna_choice = input("Optimization complete. Do you want to enter Q&A mode on the original resume? (y/n): ").strip().lower()
        if qna_choice in ['y', 'yes']:
            interactive_qna(resume_text)
    except KeyboardInterrupt:
        print("\nExiting...")
        sys.exit(0)


if __name__ == "__main__":
    main()

