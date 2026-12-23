"""Shared recognition of standalone section titles in plain-text resumes."""

import re

_HEADING = re.compile(
    r"(?:"
    r"about(?: me)?|(?:career |professional |personal |executive )?"
    r"(?:profile|summary|objective|highlights)|"
    r"summary of qualifications|(?:professional |work |employment |relevant |industry |"
    r"leadership |volunteer |research |teaching |career )?(?:experience|history)|employment|"
    r"(?:technical |core |key |additional |professional |soft )?(?:skills|competencies|"
    r"expertise|qualifications|strengths)|technologies|tech(?:nology)? stack|"
    r"(?:skills|tools) (?:&|and) (?:technologies|tools|interests|abilities|expertise)|"
    r"(?:selected |technical |key |personal |selected technical )?projects|"
    r"(?:professional )?(?:education|certifications?|training|development)|"
    r"education (?:&|and) (?:training|certifications?|qualifications)|"
    r"licen[sc]es (?:&|and) certifications|"
    r"(?:key |selected |professional )?(?:accomplishments|achievements|awards|publications)|"
    r"languages|interests|volunteering|volunteer work|community involvement|memberships|"
    r"community (?:&|and) leadership|courses(?: (?:&|and) training)?|"
    r"additional information|references|referees|contact(?: information| details)?"
    r")",
    re.IGNORECASE,
)


def is_section_heading(line: str) -> bool:
    # Uppercase alone is ambiguous. Names, employers and role titles often use it too.
    title = " ".join(line.split()).removesuffix(":").strip()
    return bool(_HEADING.fullmatch(title))
