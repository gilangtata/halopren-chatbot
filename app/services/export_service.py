from datetime import datetime
from pathlib import Path
import tempfile
import io
from typing import Dict, Any, List, Optional
import uuid
from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML, CSS
from docxtpl import DocxTemplate

from app.repositories.content_history import ContentVersionRepository
from app.core.database import get_db_session


class ExportService:
    """
    Service for generating export documents in PDF and DOCX formats.
    Supports different content types with appropriate templates.
    """

    def __init__(self):
        # Initialize Jinja2 environment
        self.jinja_env = Environment(
            loader=FileSystemLoader('templates/export'),
            autoescape=select_autoescape(['html', 'xml']),
            trim_blocks=True,
            lstrip_blocks=True
        )

        # Initialize content repository
        self.content_repository = ContentVersionRepository()

        # Content type mapping to templates
        self.content_templates = {
            'bahan_ajar': {
                'html': 'bahan_ajar.html',
                'docx': None  # Will be created programmatically
            },
            'rpp': {
                'html': 'rpp.html',
                'docx': None  # Will be created programmatically
            },
            'quiz': {
                'html': 'quiz.html',
                'docx': None  # Will be created programmatically
            }
        }

        # Initialize base docx templates (create minimal templates)
        self._initialize_docx_templates()

    def _initialize_docx_templates(self):
        """Initialize base DOCX templates for each content type"""
        # In a production environment, these would be pre-designed Word templates
        # For now, we'll create them programmatically with basic structure
        self.docx_templates = {
            'bahan_ajar': self._create_bahan_ajar_template(),
            'rpp': self._create_rpp_template(),
            'quiz': self._create_quiz_template()
        }

    def _create_bahan_ajar_template(self):
        """Create a basic DOCX template for teaching materials"""
        # This would typically be a pre-designed Word template
        # For implementation, we'll create a basic structure
        return {
            'title': 'Materi Ajar',
            'styles': {
                'title': {'bold': True, 'size': 16},
                'heading': {'bold': True, 'size': 14},
                'normal': {'size': 11},
                'subtitle': {'italic': True, 'size': 12}
            }
        }

    def _create_rpp_template(self):
        """Create a basic DOCX template for lesson plans"""
        return {
            'title': 'Rencana Pelaksanaan Pembelajaran',
            'sections': [
                'Tujuan Pembelajaran',
                'Materi Pembelajaran',
                'Metode Pembelajaran',
                'Sumber Belajar',
                'Tahapan Pembelajaran',
                'Penilaian Pembelajaran'
            ],
            'styles': {
                'title': {'bold': True, 'size': 16},
                'section': {'bold': True, 'size': 14},
                'subsection': {'bold': True, 'size': 12},
                'normal': {'size': 11}
            }
        }

    def _create_quiz_template(self):
        """Create a basic DOCX template for quiz materials"""
        return {
            'title': 'Evaluasi Pembelajaran',
            'sections': [
                'Soal Pilihan Ganda',
                'Soal Essay',
                'Soal Jawaban Pendek',
                'Soal Benar/Salah'
            ],
            'styles': {
                'title': {'bold': True, 'size': 16},
                'section': {'bold': True, 'size': 14},
                'question': {'bold': True, 'size': 12},
                'options': {'size': 11}
            }
        }

    async def generate_document(self, content_id: uuid.UUID, format: str) -> io.BytesIO:
        """
        Generate a document for the specified content in the requested format.

        Args:
            content_id: UUID of the content to export
            format: Export format ('pdf' or 'docx')

        Returns:
            BytesIO object containing the generated document

        Raises:
            ValueError: If content not found or format not supported
            Exception: If document generation fails
        """
        if format not in ['pdf', 'docx']:
            raise ValueError(f"Unsupported format: {format}")

        # Get content from database
        async with get_db_session() as session:
            content = await self.content_repository.get_by_content_id(session, content_id)
            if not content:
                raise ValueError(f"Content with ID {content_id} not found")

            # Parse content data
            content_data = self._parse_content_data(content)

        # Select appropriate template based on content type and format
        content_type = content.content_type
        if content_type not in self.content_templates:
            raise ValueError(f"Unsupported content type: {content_type}")

        if format == 'pdf':
            return await self._generate_pdf(content_data, content_type)
        else:  # docx
            return await self._generate_docx(content_data, content_type)

    def _parse_content_data(self, content) -> Dict[str, Any]:
        """Parse raw content data into template-friendly format"""
        # Extract content JSON if it exists
        content_data = {
            'title': content.title,
            'content_id': str(content.id),
            'created_at': content.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'generated_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'subject': getattr(content, 'subject', 'Tidak Diketahui'),
            'grade': getattr(content, 'grade', 'Tidak Diketahui'),
            'topic': getattr(content, 'topic', 'Tidak Diketahui'),
            'duration': getattr(content, 'duration', '60'),
            'total_questions': getattr(content, 'total_questions', '0'),
            'instructions': getattr(content, 'instructions', 'Jawab semua pertanyaan dengan sebaik-baiknya.')
        }

        # Parse content based on type
        if content.content_type == 'bahan_ajar':
            content_data.update(self._parse_bahan_ajar_content(content))
        elif content.content_type == 'rpp':
            content_data.update(self._parse_rpp_content(content))
        elif content.content_type == 'quiz':
            content_data.update(self._parse_quiz_content(content))

        return content_data

    def _parse_bahan_ajar_content(self, content) -> Dict[str, Any]:
        """Parse content for teaching materials"""
        content_json = content.content_json if hasattr(content, 'content_json') else {}

        return {
            'summary': content_json.get('summary', ''),
            'objectives': content_json.get('objectives', []),
            'introduction': content_json.get('introduction', ''),
            'key_concepts': content_json.get('key_concepts', []),
            'main_content': content_json.get('main_content', ''),
            'examples': content_json.get('examples', []),
            'activities': content_json.get('activities', []),
            'conclusion': content_json.get('conclusion', ''),
            'additional_resources': content_json.get('additional_resources', [])
        }

    def _parse_rpp_content(self, content) -> Dict[str, Any]:
        """Parse content for lesson plans"""
        content_json = content.content_json if hasattr(content, 'content_json') else {}

        return {
            'competency_basic': content_json.get('competency_basic', ''),
            'competency_main': content_json.get('competency_main', ''),
            'specific_objectives': content_json.get('specific_objectives', []),
            'competency_indicators': content_json.get('competency_indicators', ''),
            'main_material': content_json.get('main_material', ''),
            'learning_activities': content_json.get('learning_activities', []),
            'approach': content_json.get('approach', ''),
            'methods': content_json.get('methods', []),
            'techniques': content_json.get('techniques', []),
            'text_resources': content_json.get('text_resources', []),
            'digital_resources': content_json.get('digital_resources', []),
            'teaching_media': content_json.get('teaching_media', []),
            'learning_phases': content_json.get('learning_phases', []),
            'assessment_techniques': content_json.get('assessment_techniques', []),
            'assessment_instruments': content_json.get('assessment_instruments', []),
            'assessment_criteria': content_json.get('assessment_criteria', ''),
            'evaluation_points': content_json.get('evaluation_points', []),
            'reflection_questions': content_json.get('reflection_questions', [])
        }

    def _parse_quiz_content(self, content) -> Dict[str, Any]:
        """Parse content for quiz materials"""
        content_json = content.content_json if hasattr(content, 'content_json') else {}

        return {
            'multiple_choice_questions': content_json.get('multiple_choice_questions', []),
            'essay_questions': content_json.get('essay_questions', []),
            'short_answer_questions': content_json.get('short_answer_questions', []),
            'true_false_questions': content_json.get('true_false_questions', []),
            'answer_key': content_json.get('answer_key', [])
        }

    async def _generate_pdf(self, content_data: Dict[str, Any], content_type: str) -> io.BytesIO:
        """Generate PDF document from HTML template"""
        try:
            # Load Jinja2 template
            template = self.jinja_env.get_template(f"{content_type}.html")
            html_content = template.render(**content_data)

            # Generate PDF with WeasyPrint
            pdf_buffer = io.BytesIO()
            HTML(string=html_content).write_pdf(pdf_buffer)

            return pdf_buffer

        except Exception as e:
            raise Exception(f"Failed to generate PDF: {str(e)}")

    async def _generate_docx(self, content_data: Dict[str, Any], content_type: str) -> io.BytesIO:
        """Generate DOCX document from template"""
        try:
            # For DOCX, we'll create a basic structure since we don't have pre-made templates
            docx_buffer = io.BytesIO()

            if content_type == 'bahan_ajar':
                await self._generate_bahan_ajar_docx(docx_buffer, content_data)
            elif content_type == 'rpp':
                await self._generate_rpp_docx(docx_buffer, content_data)
            elif content_type == 'quiz':
                await self._generate_quiz_docx(docx_buffer, content_data)

            return docx_buffer

        except Exception as e:
            raise Exception(f"Failed to generate DOCX: {str(e)}")

    async def _generate_bahan_ajar_docx(self, buffer: io.BytesIO, content_data: Dict[str, Any]):
        """Generate DOCX for teaching materials"""
        # This would use python-docx-template with a proper Word template
        # For now, create a basic DOCX structure

        try:
            from docx import Document
            from docx.shared import Pt, Inches
            from docx.enum.text import WD_ALIGN_PARAGRAPH

            doc = Document()

            # Title
            title = doc.add_paragraph()
            title_run = title.add_run(content_data['title'])
            title_run.bold = True
            title_run.font.size = Pt(16)
            title.alignment = WD_ALIGN_PARAGRAPH.CENTER

            # Metadata
            metadata = doc.add_paragraph()
            metadata_run = metadata.add_run(f"Subject: {content_data['subject']} | Grade: {content_data['grade']}")
            metadata_run.font.size = Pt(10)
            metadata_run.italic = True

            # Summary
            if content_data.get('summary'):
                summary = doc.add_paragraph()
                summary_run = summary.add_run("Summary:")
                summary_run.bold = True
                summary_run.font.size = Pt(12)

                content_para = doc.add_paragraph()
                content_run = content_para.add_run(content_data['summary'])
                content_run.font.size = Pt(11)

            # Objectives
            if content_data.get('objectives'):
                objectives = doc.add_paragraph()
                objectives_run = objectives.add_run("Learning Objectives:")
                objectives_run.bold = True
                objectives_run.font.size = Pt(12)

                for i, obj in enumerate(content_data['objectives'], 1):
                    obj_para = doc.add_paragraph(f"{i}. {obj}")
                    obj_para.paragraph_format.left_indent = Inches(0.25)

            # Main content
            if content_data.get('main_content'):
                main_section = doc.add_paragraph()
                main_section_run = main_section.add_run("Main Content:")
                main_section_run.bold = True
                main_section_run.font.size = Pt(12)

                content_para = doc.add_paragraph(content_data['main_content'])
                content_para.paragraph_format.left_indent = Inches(0.25)

            # Save to buffer
            doc.save(buffer)

        except ImportError:
            raise Exception("python-docx library not available")

    async def _generate_rpp_docx(self, buffer: io.BytesIO, content_data: Dict[str, Any]):
        """Generate DOCX for lesson plans"""
        try:
            from docx import Document

            doc = Document()

            # Title
            title = doc.add_paragraph()
            title_run = title.add_run("Rencana Pelaksanaan Pembelajaran")
            title_run.bold = True
            title_run.font.size = Pt(16)

            doc.add_paragraph(content_data['title'])

            # Basic sections
            sections = [
                "Tujuan Pembelajaran",
                "Materi Pembelajaran",
                "Metode Pembelajaran",
                "Tahapan Pembelajaran",
                "Penilaian Pembelajaran"
            ]

            for section in sections:
                section_para = doc.add_paragraph(section)
                section_para.style = 'Heading 1'

                # Add placeholder content
                content_para = doc.add_paragraph("Content goes here...")
                content_para.paragraph_format.left_indent = Inches(0.25)

            doc.save(buffer)

        except ImportError:
            raise Exception("python-docx library not available")

    async def _generate_quiz_docx(self, buffer: io.BytesIO, content_data: Dict[str, Any]):
        """Generate DOCX for quiz materials"""
        try:
            from docx import Document

            doc = Document()

            # Title
            title = doc.add_paragraph()
            title_run = title.add_run("Evaluasi Pembelajaran")
            title_run.bold = True
            title_run.font.size = Pt(16)

            doc.add_paragraph(content_data['title'])

            # Questions section
            questions = doc.add_paragraph("Questions:")
            questions.style = 'Heading 1'

            # Add sample question
            question_para = doc.add_paragraph("1. This is a sample question...")
            question_para.paragraph_format.left_indent = Inches(0.25)

            doc.save(buffer)

        except ImportError:
            raise Exception("python-docx library not available")