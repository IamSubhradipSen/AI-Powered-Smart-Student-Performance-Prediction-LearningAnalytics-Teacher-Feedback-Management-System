"""B.Tech Data Science (2024 batch) curriculum: catalogue, credit limits and the 8-semester plan.

SOURCE: the "Curriculum" report supplied with the project (course codes, titles, L-T-P-J, credits, category limits).
ASSUMPTIONS (the report does not say these - they are editable data, not rules of the software):
  * which semester each course is placed in (basic -> advanced, prerequisites respected);
  * which specialization / open-elective courses were chosen to reach the required 21 / 9 credits;
  * non-graded requirements (NGCR) and the bridge course are tracked as credit requirements only, not graded.
"""
from __future__ import annotations

# category: (description, credits required (minimum), maximum credits, graded?, order)
CATEGORIES = {
    "FC": ("Foundation Core", 53, 53, 1, 1),
    "DLES": ("Discipline-linked Engineering Sciences", 12, 12, 1, 2),
    "DC": ("Discipline Core", 47, 47, 1, 3),
    "SPE": ("Specialization Elective", 21, 21, 1, 4),
    "PI": ("Projects and Internship", 9, 9, 1, 5),
    "OE": ("Open Elective", 9, 9, 1, 6),
    "BC": ("Bridge Course", 0, 0, 0, 7),
    "NGCR": ("Non-graded Core Requirement", 11, 11, 0, 8),
}

T, L, E, J, S, O, B = "Theory", "Lab", "Embedded", "Project", "Soft skill", "Online", "Basket"
# (code, title, category, type, ltpj, credits)
FC = [
    ("BCHY101L", "Engineering Chemistry", T, "3-0-0-0", 3), ("BCHY101P", "Engineering Chemistry Lab", L, "0-0-2-0", 1),
    ("BCSE101E", "Computer Programming: Python", E, "1-0-4-0", 3), ("BCSE102L", "Structured and Object-Oriented Programming", T, "2-0-0-0", 2),
    ("BCSE102P", "Structured and Object-Oriented Programming Lab", L, "0-0-4-0", 2), ("BCSE103E", "Computer Programming: Java", E, "1-0-4-0", 3),
    ("BEEE102L", "Basic Electrical and Electronics Engineering", T, "3-0-0-0", 3), ("BEEE102P", "Basic Electrical and Electronics Engineering Lab", L, "0-0-2-0", 1),
    ("BENG101L", "Technical English Communication", T, "2-0-0-0", 2), ("BENG101P", "Technical English Communication Lab", L, "0-0-2-0", 1),
    ("BENG102P", "Technical Report Writing", L, "0-0-2-0", 1), ("BFLE200L", "B.Tech. Foreign Language (basket)", B, "0-0-0-0", 2),
    ("BHSM200L", "B.Tech. HSM Elective (basket)", B, "0-0-0-0", 3), ("BMAT101L", "Calculus", T, "3-0-0-0", 3),
    ("BMAT101P", "Calculus Lab", L, "0-0-2-0", 1), ("BMAT102L", "Differential Equations and Transforms", T, "3-1-0-0", 4),
    ("BMAT201L", "Complex Variables and Linear Algebra", T, "3-1-0-0", 4), ("BMAT202L", "Probability and Statistics", T, "3-0-0-0", 3),
    ("BMAT202P", "Probability and Statistics Lab", L, "0-0-2-0", 1), ("BPHY101L", "Engineering Physics", T, "3-0-0-0", 3),
    ("BPHY101P", "Engineering Physics Lab", L, "0-0-2-0", 1), ("BSTS101P", "Quantitative Skills Practice I", S, "0-0-3-0", 1.5),
    ("BSTS102P", "Quantitative Skills Practice II", S, "0-0-3-0", 1.5), ("BSTS201P", "Qualitative Skills Practice I", S, "0-0-3-0", 1.5),
    ("BSTS202P", "Qualitative Skills Practice II", S, "0-0-3-0", 1.5),
]
DLES = [
    ("BECE102L", "Digital Systems Design", T, "3-0-0-0", 3), ("BECE102P", "Digital Systems Design Lab", L, "0-0-2-0", 1),
    ("BECE204L", "Microprocessors and Microcontrollers", T, "3-0-0-0", 3), ("BECE204P", "Microprocessors and Microcontrollers Lab", L, "0-0-2-0", 1),
    ("BMAT205L", "Discrete Mathematics and Graph Theory", T, "3-1-0-0", 4),
]
DC = [
    ("BCSE202L", "Data Structures and Algorithms", T, "3-0-0-0", 3), ("BCSE202P", "Data Structures and Algorithms Lab", L, "0-0-2-0", 1),
    ("BCSE203E", "Web Programming", E, "1-0-4-0", 3), ("BCSE204L", "Design and Analysis of Algorithms", T, "3-0-0-0", 3),
    ("BCSE204P", "Design and Analysis of Algorithms Lab", L, "0-0-2-0", 1), ("BCSE205L", "Computer Architecture and Organization", T, "3-0-0-0", 3),
    ("BCSE301L", "Software Engineering", T, "3-0-0-0", 3), ("BCSE301P", "Software Engineering Lab", L, "0-0-2-0", 1),
    ("BCSE302L", "Database Systems", T, "3-0-0-0", 3), ("BCSE302P", "Database Systems Lab", L, "0-0-2-0", 1),
    ("BCSE303L", "Operating Systems", T, "3-0-0-0", 3), ("BCSE303P", "Operating Systems Lab", L, "0-0-2-0", 1),
    ("BCSE304L", "Theory of Computation", T, "3-0-0-0", 3), ("BCSE305L", "Embedded Systems", T, "3-0-0-0", 3),
    ("BCSE306L", "Artificial Intelligence", T, "3-0-0-0", 3), ("BCSE307L", "Compiler Design", T, "3-0-0-0", 3),
    ("BCSE307P", "Compiler Design Lab", L, "0-0-2-0", 1), ("BCSE308L", "Computer Networks", T, "3-0-0-0", 3),
    ("BCSE308P", "Computer Networks Lab", L, "0-0-2-0", 1), ("BCSE309L", "Cryptography and Network Security", T, "3-0-0-0", 3),
    ("BCSE309P", "Cryptography and Network Security Lab", L, "0-0-2-0", 1),
]
SPE = [
    ("BCSE206L", "Foundations of Data Science", T, "3-0-0-0", 3), ("BCSE207L", "Programming for Data Science", T, "2-0-0-0", 2),
    ("BCSE207P", "Programming for Data Science Lab", L, "0-0-2-0", 1), ("BCSE208L", "Data Mining", T, "2-0-0-0", 2),
    ("BCSE208P", "Data Mining Lab", L, "0-0-2-0", 1), ("BCSE209L", "Machine Learning", T, "3-0-0-0", 3),
    ("BCSE209P", "Machine Learning Lab", L, "0-0-2-0", 1), ("BCSE331L", "Exploratory Data Analysis", T, "2-0-0-0", 2),
    ("BCSE331P", "Exploratory Data Analysis Lab", L, "0-0-2-0", 1), ("BCSE332L", "Deep Learning", T, "3-0-0-0", 3),
    ("BCSE332P", "Deep Learning Lab", L, "0-0-2-0", 1), ("BCSE333L", "Statistical Inference", T, "2-0-0-0", 2),
    ("BCSE333P", "Statistical Inference Lab", L, "0-0-2-0", 1), ("BCSE334L", "Predictive Analytics", T, "3-0-0-0", 3),
    ("BCSE335L", "Healthcare Data Analytics", T, "3-0-0-0", 3), ("BCSE336L", "Financial Data Analytics", T, "2-0-0-0", 2),
    ("BCSE336P", "Financial Data Analytics Lab", L, "0-0-2-0", 1),
]
PI = [
    ("BCSE399J", "Summer Industrial Internship", J, "0-0-0-0", 1), ("BCSE497J", "Project - I", J, "0-0-0-0", 3),
    ("BCSE498J", "Project - II / Internship", J, "0-0-0-0", 5), ("BCSE499J", "One Semester Internship", J, "0-0-0-0", 14),
]
_OE_RAW = [
    ("BCSE355L", "Cloud Architecture Design", 3), ("BCSE391J", "Technical Answers to Real Problems Project", 3), ("BCSE392J", "Design Project", 3),
    ("BCSE393J", "Laboratory Project", 3), ("BCSE394J", "Product Development Project", 3), ("BCSE396J", "Reading Course", 3),
    ("BCSE397J", "Special Project", 3), ("BCSE398J", "Simulation Project", 3), ("BHUM201L", "Mass Communication", 3), ("BHUM202L", "Rural Development", 3),
    ("BHUM203L", "Introduction to Psychology", 3), ("BHUM204L", "Industrial Psychology", 3), ("BHUM205L", "Development Economics", 3),
    ("BHUM206L", "International Economics", 3), ("BHUM207L", "Engineering Economics", 3), ("BHUM208L", "Economics of Strategy", 3),
    ("BHUM209L", "Game Theory", 3), ("BHUM210E", "Econometrics", 3), ("BHUM211L", "Behavioral Economics", 3),
    ("BHUM212L", "Mathematics for Economic Analysis", 3), ("BHUM213L", "Corporate Social Responsibility", 3), ("BHUM214L", "Political Science", 3),
    ("BHUM215L", "International Relations", 3), ("BHUM216L", "Indian Culture and Heritage", 3), ("BHUM217L", "Contemporary India", 3),
    ("BHUM218L", "Financial Management", 3), ("BHUM219L", "Principles of Accounting", 3), ("BHUM220L", "Financial Markets and Institutions", 3),
    ("BHUM221L", "Economics of Money, Banking and Financial Markets", 3), ("BHUM222L", "Security Analysis and Portfolio Management", 3),
    ("BHUM223L", "Options, Futures and other Derivatives", 3), ("BHUM224L", "Fixed Income Securities", 3), ("BHUM225L", "Personal Finance", 3),
    ("BHUM226L", "Corporate Finance", 3), ("BHUM227L", "Financial Statement Analysis", 3), ("BHUM228L", "Cost and Management Accounting", 3),
    ("BHUM229L", "Mind, Embodiment and Technology", 3), ("BHUM230L", "Health Humanities in Biotechnological Era", 3),
    ("BHUM231L", "Reproductive Choices for a Sustainable Society", 3), ("BHUM232L", "Introduction to Sustainable Aging", 3),
    ("BHUM233L", "Environmental Psychology", 3), ("BHUM234L", "Indian Psychology", 3), ("BHUM235E", "Psychology of Wellness", 3),
    ("BMGT108L", "Entrepreneurship", 3), ("BSTS301P", "Advanced Competitive Coding - I", 1.5), ("BSTS302P", "Advanced Competitive Coding - II", 1.5),
    ("CFOC003M", "Strategy And Technology: A Practical Primer", 4), ("CFOC122M", "Educational Leadership", 3), ("CFOC191M", "Forests and their Management", 3),
    ("CFOC223M", "Privacy and Security in Online Social Media", 3), ("CFOC306M", "Social Networks", 3), ("CFOC384M", "Entrepreneurship Essentials", 3),
    ("CFOC406M", "Human Behaviour", 2), ("CFOC543M", "International Business", 3), ("CFOC570M", "Public Speaking", 3), ("CFOC575M", "Wildlife Ecology", 3),
    ("CFOC612M", "Business Fundamentals for Entrepreneurs", 3), ("CFOC631M", "Conservation Geography", 3), ("CFOC633M", "Environment and Development", 4),
    ("CFOC642M", "Conservation Economics", 3), ("CFOC651M", "Psychology of Stress, Health and Well-being", 3), ("CFOC692M", "Education for Sustainable Development", 3),
    ("CFOC721M", "AI in Human Resource Management", 3), ("CFOC727M", "Introduction to Large Language Models (LLMs)", 3), ("CFOC757M", "Mental Health and Wellbeing", 3),
    ("CFOC811M", "Introduction to Launch Vehicle Analysis and Design", 2), ("CFOC816M", "Drone Surveying", 1),
    ("CFOC819M", "Quantum Computing: Algorithms and Limitations Through the Query Model", 3), ("CFOC822M", "Games and Information", 3),
    ("CFOC833M", "Foundations of Accounting and Finance", 3), ("CFOC837M", "Public Organization and Management", 3), ("CFOC854M", "Human Computer Interaction", 3),
    ("CFOC917M", "Biodiversity for Sustainability", 4),
]
_OE_KIND = {"L": (T, "3-0-0-0"), "E": (E, "2-0-2-0"), "J": (J, "0-0-0-0"), "P": (S, "0-0-3-0"), "M": (O, "0-0-0-0")}
OE = [(c, t, *_OE_KIND[c[-1]], cr) for c, t, cr in _OE_RAW]
BC = [("BENG101N", "Effective English Communication", L, "0-0-4-0", 2)]
NGCR = [("BCHY102N", "Environmental Sciences", O, "0-0-0-0", 2), ("BCSE101N", "Introduction to Engineering", J, "0-0-0-0", 1),
        ("BEXC100N", "Extracurricular Activities / Co-Curricular Activities - B.Tech. Programmes", B, "0-0-0-0", 2),
        ("BHUM101N", "Ethics and Values", O, "0-0-0-0", 2), ("BSSC101N", "Essence of Traditional Knowledge", O, "0-0-0-0", 2),
        ("BSSC102N", "Indian Constitution", O, "0-0-0-0", 2)]

CATALOGUE: list[tuple[str, str, str, str, str, float]] = (
    [(c, t, "FC", ty, l, cr) for c, t, ty, l, cr in FC] + [(c, t, "DLES", ty, l, cr) for c, t, ty, l, cr in DLES]
    + [(c, t, "DC", ty, l, cr) for c, t, ty, l, cr in DC] + [(c, t, "SPE", ty, l, cr) for c, t, ty, l, cr in SPE]
    + [(c, t, "PI", ty, l, cr) for c, t, ty, l, cr in PI] + [(c, t, "OE", ty, l, cr) for c, t, ty, l, cr in OE]
    + [(c, t, "BC", ty, l, cr) for c, t, ty, l, cr in BC] + [(c, t, "NGCR", ty, l, cr) for c, t, ty, l, cr in NGCR])

# The 8-semester plan (graded courses). Every other catalogue course stays in its elective pool.
PLAN: dict[int, list[str]] = {
    1: ["BMAT101L", "BMAT101P", "BCSE101E", "BPHY101L", "BPHY101P", "BENG101L", "BENG101P", "BSTS101P", "BEEE102L", "BEEE102P"],
    2: ["BMAT102L", "BCHY101L", "BCHY101P", "BCSE102L", "BCSE102P", "BCSE103E", "BENG102P", "BSTS102P", "BECE102L", "BECE102P"],
    3: ["BMAT201L", "BMAT205L", "BCSE202L", "BCSE202P", "BCSE205L", "BECE204L", "BECE204P", "BSTS201P"],
    4: ["BMAT202L", "BMAT202P", "BCSE204L", "BCSE204P", "BCSE203E", "BCSE302L", "BCSE302P", "BCSE206L", "BSTS202P", "BFLE200L"],
    5: ["BCSE303L", "BCSE303P", "BCSE301L", "BCSE301P", "BCSE207L", "BCSE207P", "BCSE209L", "BCSE209P", "BHSM200L", "BCSE304L"],
    6: ["BCSE306L", "BCSE308L", "BCSE308P", "BCSE208L", "BCSE208P", "BCSE332L", "BCSE332P", "BCSE331L", "BCSE305L"],
    7: ["BCSE307L", "BCSE307P", "BCSE399J", "BCSE497J", "CFOC727M", "BCSE355L", "BCSE333L"],
    8: ["BCSE498J", "BCSE309L", "BCSE309P", "BMGT108L"],
}
