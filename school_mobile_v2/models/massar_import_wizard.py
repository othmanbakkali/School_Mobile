import base64
import io
import re
import unicodedata
from odoo import models, fields, api
from odoo.exceptions import UserError

try:
    import openpyxl
except ImportError:
    openpyxl = None


def _norm_text(s):
    """Normalize Arabic and French text for resilient matching."""
    if not s:
        return ''
    s = str(s).strip().lower()
    # Remove Arabic tatweel and diacritics
    s = re.sub(r'[\u0640\u064b-\u065f\u0670]', '', s)
    # Normalize French accents (é -> e, è -> e, ç -> c, etc.) while preserving Arabic letters
    s = ''.join(ch for ch in unicodedata.normalize('NFD', s) if unicodedata.category(ch) != 'Mn')
    # Normalize Arabic alef, teh marbuta, alef maksura
    s = s.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    s = s.replace('ة', 'ه').replace('ى', 'ي')
    # Normalize French apostrophes / punctuation
    s = s.replace('’', "'").replace('`', "'")
    s = re.sub(r'[\r\n\t]+', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def _norm_tokens(s):
    """Return sorted set of normalized tokens (handles First Last vs Last First)."""
    n = _norm_text(s)
    # Strip punctuation
    n = re.sub(r'[^\w\u0600-\u06ff\s]', ' ', n)
    return set(t for t in n.split() if t)


def _parse_mark(val):
    """Parse a numeric mark from Excel cell value, supporting comma decimals."""
    if val is None or val == '':
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(',', '.')
    if not s or s == '-':
        return None
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


# Keyword rules to map MASSAR Excel component headers to Odoo school.sub.subject codes/names
SUB_SUBJECT_KEYWORD_MAP = [
    # Français
    (['activites de prod', 'production de l', 'prod. ecrite', 'exercices ecrits'], ['FR-ECR', 'production']),
    (['lexique', 'vocabulaire'], ['FR-LEX', 'lexique']),
    (['grammaire'], ['FR-GRA', 'grammaire']),
    (['conjugaison'], ['FR-CON', 'conjugaison']),
    (['orthographe', 'dictee'], ['FR-ORT', 'orthographe']),
    (['graphisme', 'ecriture', 'copie'], ['FR-COP', 'copie']),
    (['activites orales', 'communication et actes', 'communication'], ['FR-ORA', 'orales']),
    (['poesie', 'comptine', 'chant', 'diction'], ['FR-POE', 'poesie']),
    (['activites de lecture', 'lecture'], ['FR-LEC', 'lecture']),
    (['projet de classe'], ['FR-PRO', 'projet']),
    # Arabe
    (['التعبير الكتابي', 'انشاء'], ['AR-EXP', 'التعبير']),
    (['القراءه', 'فهم المقروء'], ['AR-LEC', 'القراءة']),
    (['الاملاء'], ['AR-ORT', 'الإملاء']),
    (['الاستماع والتحدث', 'التواصل الشفهي', 'التواصل الشفوي'], ['AR-ORA', 'التحدث']),
    (['التطبيقات الكتابيه', 'الشكل', 'تمارين كتابيه', 'الخط', 'النقل'], ['AR-APP', 'التطبيقات']),
    (['التراكيب'], ['AR-TRA', 'التراكيب']),
    (['الصرف والتحويل'], ['AR-SAR', 'الصرف']),
    (['مشروع الوحده'], ['AR-PRO', 'مشروع']),
    # الاجتماعيات
    (['التاريخ'], ['SOC-HIS', 'التاريخ']),
    (['الجغرافيه', 'الجغرافيا'], ['SOC-GEO', 'الجغرافيا']),
    (['التربيه المدنيه'], ['SOC-CIV', 'المدنية']),
    # Single-component subjects
    (['الرياضيات', 'mathematiques'], ['الرياضيات']),
    (['النشاط العلمي', 'sciences'], ['النشاط العلمي']),
    (['اللغه الانجليزيه', 'english', 'anglais'], ['ENG', 'English']),
    (['المعلوميات', 'informatique'], ['INFO', 'Informatique']),
    (['التربيه البدنيه', 'eps', 'physical'], ['EPS', 'البدنية']),
    (['التربيه الفنيه', 'التربيه التشكيليه', 'arts'], ['ART-DES', 'التشكيلية']),
]


class SchoolMassarImportWizard(models.TransientModel):
    _name = 'school.massar.import.wizard'
    _description = 'Assistant d\'Importation des Notes MASSAR (Excel)'

    file = fields.Binary(string='Fichier Excel MASSAR (.xlsx)', required=True)
    filename = fields.Char(string='Nom du fichier')
    level_id = fields.Many2one('school.level', string='Niveau / Classe (Optionnel - Détecté auto)')
    subject_id = fields.Many2one('school.subject', string='Matière (Optionnel - Détectée auto)')
    semester = fields.Selection([
        ('S1', 'Semestre 1 (الدورة الأولى)'),
        ('S2', 'Semestre 2 (الدورة الثانية)')
    ], string='Semestre (Optionnel - Détecté auto)')
    cc_type = fields.Selection([
        ('cc1', 'CC1 (الفرض الأول)'),
        ('cc2', 'CC2 (الفرض الثاني)')
    ], string='Type de Contrôle (Optionnel - Détecté auto)')

    @api.model
    def _register_hook(self):
        super()._register_hook()
        try:
            model = self.env['ir.model'].sudo().search([('model', '=', 'school.massar.import.wizard')], limit=1)
            if model:
                access = self.env['ir.model.access'].sudo().search([('model_id', '=', model.id)], limit=1)
                if not access:
                    self.env['ir.model.access'].sudo().create({
                        'name': 'school.massar.import.wizard access',
                        'model_id': model.id,
                        'perm_read': True,
                        'perm_write': True,
                        'perm_create': True,
                        'perm_unlink': True,
                    })
        except Exception:
            pass

    def _find_subject(self, detected_subject):
        if self.subject_id:
            return self.subject_id
        if not detected_subject:
            return False

        Subject = self.env['school.subject']
        target = Subject.search([
            '|', ('name', 'ilike', detected_subject),
            ('code', 'ilike', detected_subject)
        ], limit=1)
        if target:
            return target

        norm = _norm_text(detected_subject)
        keyword_patterns = [
            (['عرب', 'arab'], ['عربية', 'AR']),
            (['فرنس', 'fran', 'fr'], ['français', 'FR']),
            (['رياضيات', 'math'], ['math', 'MATH']),
            (['اسلام', 'islam'], ['إسلام', 'ISLAM']),
            (['اجتماع', 'hist', 'geo'], ['اجتماع', 'SOC']),
            (['علم', 'sci'], ['علم', 'SCI']),
            (['فن', 'art', 'تشكيل'], ['فن', 'ART']),
            (['انجليز', 'eng', 'angl'], ['إنجليزية', 'ENG']),
            (['معلوميات', 'info'], ['معلوميات', 'INFO']),
            (['بدني', 'رياضه', 'eps', 'sport', 'physical'], ['بدنية', 'EPS']),
        ]
        for triggers, targets in keyword_patterns:
            if any(t in norm for t in triggers):
                for tgt in targets:
                    rec = Subject.search(['|', ('name', 'ilike', tgt), ('code', '=', tgt)], limit=1)
                    if rec:
                        return rec
        return False

    def _find_level(self, detected_level):
        if self.level_id:
            return self.level_id
        if not detected_level:
            return False
        return self.env['school.level'].search([('name', 'ilike', detected_level)], limit=1)

    def _match_sub_subject(self, target_subject, comp_name, sub_subjects):
        """Match an Excel component column header to a school.sub.subject record."""
        if not target_subject or not sub_subjects:
            return False

        norm_comp = _norm_text(comp_name)
        # 1. Exact or direct normalized substring match
        for sub in sub_subjects:
            norm_sub = _norm_text(sub.name)
            if norm_comp == norm_sub or norm_comp in norm_sub or norm_sub in norm_comp:
                return sub

        # 2. Keyword mapping table
        for triggers, code_or_names in SUB_SUBJECT_KEYWORD_MAP:
            if any(t in norm_comp for t in triggers):
                for key in code_or_names:
                    norm_key = _norm_text(key)
                    for sub in sub_subjects:
                        if sub.code and _norm_text(sub.code) == norm_key:
                            return sub
                        if norm_key in _norm_text(sub.name):
                            return sub

        # 3. If the subject only has 1 sub-subject, map single component to it
        if len(sub_subjects) == 1:
            return sub_subjects[0]

        return False

    def _find_students(self, massar_val, student_name, target_level, all_students_cache):
        """Find all matching student records by Massar code (case-insensitive) or normalized name."""
        Student = self.env['school.student']
        matched = Student.browse()

        if massar_val:
            matched = Student.search([('massar_number', '=ilike', massar_val)])
            if matched:
                return matched

        if student_name:
            # Exact name match first
            domain = [('name', '=ilike', student_name)]
            if target_level:
                matched = Student.search(domain + [('level_id', '=', target_level.id)])
            if not matched:
                matched = Student.search(domain)
            if matched:
                return matched

            # Order-independent normalized token match (handles First Last vs Last First)
            excel_tokens = _norm_tokens(student_name)
            if len(excel_tokens) >= 2:
                candidates = [s for s in all_students_cache if not target_level or s.level_id.id == target_level.id]
                token_matches = [s for s in candidates if _norm_tokens(s.name) == excel_tokens]
                if not token_matches and target_level:
                    token_matches = [s for s in all_students_cache if _norm_tokens(s.name) == excel_tokens]
                if token_matches:
                    return Student.browse([s.id for s in token_matches])

        return matched

    def action_import_notes(self):
        self.ensure_one()
        if not openpyxl:
            raise UserError("La bibliothèque python 'openpyxl' est requise sur le serveur pour importer les fichiers Excel.")

        if not self.file:
            raise UserError("Veuillez sélectionner un fichier Excel MASSAR (.xlsx).")

        file_data = base64.b64decode(self.file)
        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_data), data_only=True)
        except Exception as e:
            raise UserError(f"Impossible de lire le fichier Excel : {e}")

        sheet = wb['NotesCC'] if 'NotesCC' in wb.sheetnames else wb.active

        detected_subject = ''
        detected_level = ''
        detected_teacher = ''
        detected_semester = self.semester or 'S1'
        detected_cc = self.cc_type or 'cc1'

        # 1. Scanner les 16 premières lignes d'entête
        for r in range(1, min(17, sheet.max_row + 1)):
            for c in range(1, min(20, sheet.max_column + 1)):
                val = str(sheet.cell(row=r, column=c).value or '').strip()
                if val in ['المادة', 'Matière']:
                    for k in range(c + 1, min(c + 5, sheet.max_column + 1)):
                        v = str(sheet.cell(row=r, column=k).value or '').strip()
                        if v:
                            detected_subject = v
                            break
                elif val in ['الاستاذ', 'الأستاذ', 'Professeur', 'Enseignant']:
                    for k in range(c + 1, min(c + 5, sheet.max_column + 1)):
                        v = str(sheet.cell(row=r, column=k).value or '').strip()
                        if v:
                            detected_teacher = v
                            break
                elif 'القسم' in val or 'المستوى' in val or 'Classe' in val:
                    for k in range(c + 1, min(c + 5, sheet.max_column + 1)):
                        v = str(sheet.cell(row=r, column=k).value or '').strip()
                        if v:
                            if not detected_level or len(v) < len(detected_level):
                                detected_level = v
                            break
                elif ('الدورة' in val or 'Semestre' in val) and not self.semester:
                    for k in range(c + 1, min(c + 5, sheet.max_column + 1)):
                        v = str(sheet.cell(row=r, column=k).value or '').strip()
                        if v:
                            if 'ثانية' in v or '2' in v or 'S2' in v:
                                detected_semester = 'S2'
                            elif 'أولى' in v or '1' in v or 'S1' in v:
                                detected_semester = 'S1'
                            break
                elif ('نقط' in val or 'الفرض' in val or 'Contrôle' in val) and not self.cc_type:
                    for k in range(c + 1, min(c + 5, sheet.max_column + 1)):
                        v = str(sheet.cell(row=r, column=k).value or '').strip()
                        if v:
                            if 'ثاني' in v or '2' in v or 'CC2' in v:
                                detected_cc = 'cc2'
                            elif 'أول' in v or '1' in v or 'CC1' in v:
                                detected_cc = 'cc1'
                            break

        # 2. Trouver la matière et le niveau dans Odoo
        target_subject = self._find_subject(detected_subject)
        if not target_subject:
            raise UserError(f"Matière introuvable dans Odoo pour '{detected_subject}'. Veuillez la sélectionner manuellement.")

        target_level = self._find_level(detected_level)
        sub_subjects = self.env['school.sub.subject'].search([('subject_id', '=', target_subject.id)])

        # 3. Créer ou associer le professeur si détecté
        teacher_rec = False
        if detected_teacher:
            teacher_rec = self.env['school.teacher'].search([('name', '=', detected_teacher)], limit=1)
            if not teacher_rec:
                teacher_rec = self.env['school.teacher'].create({
                    'name': detected_teacher,
                    'subject': target_subject.name,
                    'subject_ids': [(4, target_subject.id)]
                })
            elif target_subject not in teacher_rec.subject_ids:
                teacher_rec.write({'subject_ids': [(4, target_subject.id)]})

        # 4. Trouver la ligne d'entête des colonnes élèves (رقم التلميذ)
        header_row = -1
        massar_col = -1
        name_col = -1

        for r in range(10, min(25, sheet.max_row + 1)):
            for c in range(1, min(10, sheet.max_column + 1)):
                val = str(sheet.cell(row=r, column=c).value or '').strip()
                if 'رقم' in val and 'تلميذ' in val:
                    header_row = r
                    massar_col = c
                elif 'إسم' in val and 'تلميذ' in val:
                    name_col = c

        if header_row == -1 or massar_col == -1:
            raise UserError("Impossible de trouver la colonne 'رقم التلميذ' dans le fichier Excel.")

        # 5. Identifier les colonnes de notes (en ignorant les colonnes 'التغيب')
        component_cols = []
        seen_cols = set()
        for c in range(massar_col + 2, sheet.max_column + 1):
            comp_name = str(sheet.cell(row=header_row, column=c).value or '').strip().replace('\r', '').replace('\n', ' ')
            sub_label = str(sheet.cell(row=header_row + 1, column=c).value or '').strip()
            if not comp_name:
                continue
            if any(x in comp_name for x in ['ملاحظات', 'تاريخ', 'ID', 'الأستاذ']) or comp_name == '-':
                continue
            if 'التغيب' in sub_label or 'غياب' in sub_label:
                continue
            if c in seen_cols:
                continue
            seen_cols.add(c)
            sub_subj = self._match_sub_subject(target_subject, comp_name, sub_subjects)
            component_cols.append({
                'col': c,
                'name': comp_name,
                'sub_subject_id': sub_subj.id if sub_subj else False,
            })

        if not component_cols:
            raise UserError("Aucune colonne de notes détectée dans le fichier Excel.")

        # 6. Parcourir les lignes d'élèves et enregistrer les notes par sous-matière
        imported_count = 0
        updated_students = set()
        all_students_cache = self.env['school.student'].search([])
        Grade = self.env['school.grade']

        for r in range(header_row + 2, sheet.max_row + 1):
            massar_val = str(sheet.cell(row=r, column=massar_col).value or '').strip()
            student_name = str(sheet.cell(row=r, column=name_col).value or '').strip() if name_col != -1 else ''

            if not massar_val and not student_name:
                continue

            students = self._find_students(massar_val, student_name, target_level, all_students_cache)
            if not students:
                continue

            # Regrouper les notes par sub_subject_id (moyenne si plusieurs colonnes Excel mappent à la même sous-matière)
            marks_by_sub = {}
            for comp in component_cols:
                fmark = _parse_mark(sheet.cell(row=r, column=comp['col']).value)
                if fmark is not None:
                    sub_key = comp['sub_subject_id'] or False
                    marks_by_sub.setdefault(sub_key, []).append(fmark)

            if not marks_by_sub:
                continue

            has_sub_subjects = any(k is not False for k in marks_by_sub.keys())
            imported_sub_ids = set(k for k in marks_by_sub.keys() if k)

            for student in students:
                # Si l'élève n'a pas encore de Code Massar, le renseigner automatiquement
                if massar_val and not student.massar_number:
                    student.write({'massar_number': massar_val})

                # Nettoyer les anciennes lignes vides (0) qui faussent la moyenne de la matière
                existing_all = Grade.search([
                    ('student_id', '=', student.id),
                    ('subject_id', '=', target_subject.id),
                    ('semester', '=', detected_semester),
                ])

                for sub_id, mark_list in marks_by_sub.items():
                    avg_mark = round(sum(mark_list) / len(mark_list), 2)

                    grade_rec = existing_all.filtered(
                        lambda g: (g.sub_subject_id.id if g.sub_subject_id else False) == sub_id
                    )[:1]

                    vals = {
                        'student_id': student.id,
                        'subject_id': target_subject.id,
                        'sub_subject_id': sub_id,
                        'subject': target_subject.name,
                        'semester': detected_semester,
                        'level_id': student.level_id.id if student.level_id else (target_level.id if target_level else False),
                    }
                    if teacher_rec:
                        vals['teacher_id'] = teacher_rec.id

                    if detected_cc == 'cc1':
                        vals['cc1'] = avg_mark
                    elif detected_cc == 'cc2':
                        vals['cc2'] = avg_mark

                    if grade_rec:
                        cc1 = vals.get('cc1', grade_rec.cc1)
                        cc2 = vals.get('cc2', grade_rec.cc2)
                        oral = grade_rec.oral_mark
                        mid = grade_rec.mid_term_mark
                        comps = [x for x in [cc1, cc2, oral, mid] if x > 0]
                        vals['final_mark'] = round(sum(comps) / len(comps), 2) if comps else avg_mark
                        grade_rec.write(vals)
                    else:
                        vals['final_mark'] = avg_mark
                        Grade.create(vals)

                    imported_count += 1

                # Supprimer les lignes fantômes à 0 non concernées par l'import pour cette matière/semestre
                stale_zero_lines = existing_all.filtered(
                    lambda g: (
                        g.cc1 == 0 and g.cc2 == 0 and g.oral_mark == 0 and g.mid_term_mark == 0 and g.final_mark == 0
                    ) and (
                        (has_sub_subjects and (not g.sub_subject_id or g.sub_subject_id.id not in imported_sub_ids))
                        or (not has_sub_subjects and g.sub_subject_id)
                    )
                )
                if stale_zero_lines:
                    stale_zero_lines.unlink()

                updated_students.add(student.id)

        # 7. Notification de succès
        subject_label = target_subject.name if target_subject else detected_subject
        teacher_label = f" (Prof: {detected_teacher})" if detected_teacher else ""
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '🎉 Importation MASSAR Réussie !',
                'message': f"{imported_count} notes importées avec succès pour {len(updated_students)} élèves.\nMatière : {subject_label}{teacher_label} - Semestre : {detected_semester} ({detected_cc.upper()})",
                'sticky': False,
                'type': 'success',
            }
        }
