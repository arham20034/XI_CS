"""
practice_bank.py
Provides:
1. Complete official Sindh Textbook Board (New Curriculum 2026) end-of-chapter
   Exercise questions & full structured solutions for Chapters 1-6:
   - Short Question solutions: >= 5 points / lines.
   - Long Question (10 Marks) solutions: 6-7 headings, 15-20+ lines.
   - Diagram questions: crisp ASCII/Unicode box-and-arrow [Diagram] blocks
     (rendered cleanly in UI, Word .docx, and PDF .pdf).
2. BIEK 2027 Model-Paper-caliber Theory & Python Coding practice questions
   organized by Chapter -> Topic (every topic has MCQs, Short, and Long Qs).
3. PDF question extraction & chapter mapping (`import_pdf_into_practice_and_chapters`)
   plus rich solution lookup for official BIEK 2027 Model Paper questions.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from classifier import build_chapter_profiles, match_text_to_chapter, tokenize
from database import Database
from pdf_extractor import extract_full_pdf_text
from question_parser import (
    classify_theory_or_coding,
    compute_question_hash,
    normalize_question_text,
    parse_questions_from_text,
)


def _q(
    topic: str,
    qtype: str,
    text: str,
    ans: str,
    opts: Optional[List[str]] = None,
    cat: str = "Theory",
    marks: Optional[int] = None,
    source_ref: str = "Textbook Exercise",
) -> Dict[str, Any]:
    """Compact builder for a textbook exercise or practice question."""
    if marks is None:
        marks = 1 if qtype == "MCQ" else (3 if qtype == "Short" else 10)
    return {
        "topic": topic,
        "question_type": qtype,
        "category": cat,
        "marks": marks,
        "question_text": text,
        "options": opts or [],
        "answer": ans.strip(),
        "source_ref": source_ref,
    }


# Matched dynamically by chapter title keywords (with chapter_number fallback)
CHAPTER_CURATED_BANKS: List[Dict[str, Any]] = [
    # =========================================================================
    # CHAPTER 1: COMPUTER SYSTEMS
    # =========================================================================
    {
        "match_keywords": ("computer systems",),
        "topics": [
            "Analog, Digital Signals & Logic Gates",
            "Boolean Algebra, Circuits & K-Map",
            "Software Development Life Cycle (SDLC)",
            "OSI & TCP/IP Networking Models",
        ],
        "exercises": [
            # Ch 1 MCQs
            _q("Analog, Digital Signals & Logic Gates", "MCQ", "A digital signal has:", "(b) Only two values", ["Infinite values", "Only two values", "Three values", "Ten values"]),
            _q("Analog, Digital Signals & Logic Gates", "MCQ", "Which gate gives output 1 only when all inputs are 1?", "(b) AND gate", ["OR gate", "AND gate", "NOT gate", "NOR gate"]),
            _q("Analog, Digital Signals & Logic Gates", "MCQ", "XOR gate gives output 1 when inputs are:", "(b) Different", ["Same", "Different", "Both 0", "Both 1"]),
            _q("Software Development Life Cycle (SDLC)", "MCQ", "Which phase comes first in SDLC?", "(b) Requirement Analysis", ["Testing", "Requirement Analysis", "Coding", "Design"]),
            _q("Software Development Life Cycle (SDLC)", "MCQ", "In Agile, a short development cycle is called:", "(b) Sprint", ["Phase", "Sprint", "Module", "Release"]),
            _q("Software Development Life Cycle (SDLC)", "MCQ", "Which testing type does NOT require knowledge of code?", "(b) Black box testing", ["White box testing", "Black box testing", "Unit testing", "Code review"]),
            _q("OSI & TCP/IP Networking Models", "MCQ", "What device operates at the Network layer (Layer 3) of the OSI model?", "(c) Router", ["Hub", "Switch", "Router", "Repeater"]),
            _q("OSI & TCP/IP Networking Models", "MCQ", "How many layers does the TCP/IP model have?", "(b) 4", ["3", "4", "5", "7"]),
            _q("OSI & TCP/IP Networking Models", "MCQ", "UDP is preferred over TCP for video streaming because:", "(c) UDP is faster and has lower delay", ["UDP is more reliable", "UDP is slower but more accurate", "UDP is faster and has lower delay", "UDP guarantees delivery"]),
            _q("OSI & TCP/IP Networking Models", "MCQ", "Which OSI layer is responsible for routing packets between networks?", "(c) Network", ["Physical", "Data Link", "Network", "Transport"]),
            # Ch 1 Fill in the Blanks (5 points across 5 lines)
            _q(
                "Analog, Digital Signals & Logic Gates",
                "Short",
                "Fill in the Blanks (Unit 1): (i) An ____ gate gives output 1 only when both inputs are same. (ii) The ____ gate is also called an inverter. (iii) In Agile, a short development cycle is called a ____. (iv) SRS stands for ____. (v) UDP stands for ____.",
                """1. (i) XNOR — produces HIGH (1) when both inputs match (0,0 or 1,1).
2. (ii) NOT — single-input gate that complements its input signal.
3. (iii) Sprint — a time-boxed Agile iteration typically lasting 1 to 4 weeks.
4. (iv) Software Requirements Specification — formal document of system needs.
5. (v) User Datagram Protocol — fast, connectionless Transport layer protocol.""",
            ),
            # Ch 1 Short Questions (each >= 5 points/lines)
            _q(
                "Analog, Digital Signals & Logic Gates",
                "Short",
                "Define digital logic and give two examples of digital devices.",
                """1. Definition: Digital logic is the mathematical system used by electronic circuits to process binary values (0 and 1, or LOW and HIGH voltage levels).
2. Logic Gates: It relies on fundamental hardware building blocks called logic gates (AND, OR, NOT, NAND, NOR, XOR, XNOR) combined into decision circuits.
3. Binary Foundation: Every number, character, image, or instruction inside a modern digital system is represented and manipulated as sequences of bits (0s and 1s).
4. Reliability Advantage: Because only two discrete voltage bands exist, digital circuits resist noise, replicate data accurately, and store states in memory.
5. Examples of Digital Devices: (a) Personal Computer / CPU (ALU executes arithmetic & logic in binary) and (b) Smartphone / Digital Smartwatch.""",
            ),
            _q(
                "Analog, Digital Signals & Logic Gates",
                "Short",
                "What is the difference between analog and digital signals?",
                """| Feature | Analog Signal | Digital Signal |
|---|---|---|
| Signal Form | Continuous smooth wave varying smoothly over time | Discrete step wave jumping between binary 0 and 1 |
| Value Range | Infinite possible amplitude levels within range | Strictly two discrete logic levels (LOW=0, HIGH=1) |
| Noise Immunity | Easily distorted by cable noise and interference | High noise immunity; clean signal regeneration |
| Storage & Copy | Degrades across copies; bulky storage | Lossless copying, easy compression, and encryption |
| Examples | Human voice wave, mercury thermometer, AM radio | Computer CPU clock pulses, USB data, fiber-optic bits |""",
            ),
            _q(
                "Software Development Life Cycle (SDLC)",
                "Short",
                "Compare Waterfall and Agile models. When would we use each?",
                """| Comparison Point | Waterfall Model | Agile Model |
|---|---|---|
| Workflow Style | Strict linear phase-by-phase execution | Iterative, incremental cycles called Sprints |
| Handling Change | Difficult and costly after Design starts | Welcomes evolving client changes at every Sprint |
| Delivery Timing | Single finished release at project completion | Working software deliverables every 1–4 weeks |
| Client Involvement | Mainly at requirements sign-off and final review | Continuous collaboration, feedback, and testing |
| When to Use Each | Fixed, regulated specs (e.g. banking compliance) | Dynamic evolving apps (e.g. mobile/web software) |""",
            ),
            _q(
                "OSI & TCP/IP Networking Models",
                "Short",
                "What is the difference between an IP address and a MAC address?",
                """| Criterion | IP Address (Logical) | MAC Address (Physical) |
|---|---|---|
| OSI Layer & Role | Layer 3 (Network) — global packet routing | Layer 2 (Data Link) — local LAN hop delivery |
| Bit Format | IPv4 is 32-bit (192.168.1.10); IPv6 is 128-bit | 48-bit hexadecimal (e.g. AA:B1:59:9E:10:22) |
| Assignment | Dynamic (DHCP) or static by network admin | Permanently burned onto NIC ROM at factory |
| Router Travel | Persists end-to-end across Internet routers | Changed per local network hop; never crosses WAN |
| Resolution | Resolved to local MAC using ARP protocol | Discovered automatically inside switch MAC table |""",
            ),
            _q(
                "OSI & TCP/IP Networking Models",
                "Short",
                "Explain the difference between TCP and UDP. Give one real-life example of each.",
                """| Aspect | TCP (Transmission Control Protocol) | UDP (User Datagram Protocol) |
|---|---|---|
| Connection Type | Connection-oriented (3-way handshake setup) | Connectionless (sends packets immediately) |
| Reliability | Guarantees delivery via ACKs & retransmission | Best-effort delivery; lost packets not resent |
| Header & Speed | Larger 20-byte header; slower safety checks | Lightweight 8-byte header; ultra-fast low latency |
| Packet Order | Delivers byte stream in exact transmitted sequence | Packets may arrive out of order under traffic |
| Real-Life Example | Web browsing (HTTPS), Email (SMTP), FTP | Live video streaming, VoIP calls, Online gaming, DNS |""",
            ),
            # Ch 1 Detailed Questions (6-7 headings, 15-20+ lines + diagrams)
            _q(
                "Analog, Digital Signals & Logic Gates",
                "Long",
                "Explain all seven logic gates (AND, OR, NOT, NAND, NOR, XOR, XNOR) with their symbols, Boolean expressions, and truth tables.",
                """### 1. Introduction to Logic Gates
A logic gate is the fundamental electronic building block of a digital circuit that accepts one or more binary inputs (0 or 1) and produces a single binary output based on a Boolean rule. Computers perform all arithmetic, memory storage, and decision-making using combinations of seven standard gates.

### 2. Basic Gates (AND, OR, NOT)
- AND Gate (Y = A · B): Outputs 1 only when ALL inputs are 1. Acts like logical multiplication.
- OR Gate (Y = A + B): Outputs 1 if AT LEAST ONE input is 1. Acts like logical addition.
- NOT Gate (Y = A'): Known as an inverter; takes a single input and outputs its opposite (0->1, 1->0).

### 3. Universal Gates (NAND, NOR)
- NAND Gate (Y = (A · B)'): Equivalent to AND followed by NOT; outputs 0 only when all inputs are 1. Any Boolean circuit can be built from NAND gates alone.
- NOR Gate (Y = (A + B)'): Equivalent to OR followed by NOT; outputs 1 only when all inputs are 0. Also universal.

### 4. Exclusive Gates (XOR, XNOR)
- XOR Gate (Y = A ⊕ B = A'B + AB'): Outputs 1 only when the two inputs are DIFFERENT (0,1 or 1,0); key component in binary adders.
- XNOR Gate (Y = (A ⊕ B)' = AB + A'B'): Outputs 1 when both inputs are EQUAL (0,0 or 1,1); acts as a digital comparator.

### 5. 3D Logic Gate Symbols & Connections
[Diagram:seven_gates]

### 6. Combined 2-Input Truth Table
| A | B | AND (A·B) | OR (A+B) | NAND | NOR | XOR (A⊕B) | XNOR | NOT (A') |
|---|---|---|---|---|---|---|---|---|
| 0 | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 1 |
| 0 | 1 | 0 | 1 | 1 | 0 | 1 | 0 | 1 |
| 1 | 0 | 0 | 1 | 1 | 0 | 1 | 0 | 0 |
| 1 | 1 | 1 | 1 | 0 | 0 | 0 | 1 | 0 |

### 7. Practical Significance
Logic gates form adders, multiplexers, decoders, and memory flip-flops inside modern CPUs and embedded microcontrollers.""",
            ),
            _q(
                "Boolean Algebra, Circuits & K-Map",
                "Long",
                "Draw the truth table for the expression: Y = A' · B + C",
                """### 1. Problem Overview & Variables
The Boolean expression Y = A' · B + C contains three binary input variables: A, B, and C. Because there are n = 3 inputs, the total number of possible binary input combinations is 2^3 = 8 rows (ranging from 000 to 111).

### 2. Operator Precedence Rules
To evaluate Y accurately without ambiguity, Boolean precedence is applied in order:
1) Complement / NOT (A') is evaluated first using an Inverter gate.
2) Logical Product / AND (A' · B) is evaluated second.
3) Logical Sum / OR ((A' · B) + C) is evaluated last to produce Y.

### 3. 3D Logic Circuit Diagram
[Diagram:circuit_apb_plus_c]

### 4. Step-by-Step Evaluation Logic
- Whenever C = 1, the OR gate automatically produces Y = 1 regardless of A or B.
- Whenever C = 0, Y depends solely on A' · B, which is 1 only when A = 0 AND B = 1.
- Therefore, Y equals 1 for 5 minterms (m1, m2, m3, m5, m7) and 0 for 3 cases (m0, m4, m6).

### 5. Complete Truth Table (All 8 Combinations)
| Minterm | A | B | C | A' | A' · B | Y = A'·B + C |
|---|---|---|---|---|---|---|
| m0 | 0 | 0 | 0 | 1 | 0 | 0 |
| m1 | 0 | 0 | 1 | 1 | 0 | 1 |
| m2 | 0 | 1 | 0 | 1 | 1 | 1 |
| m3 | 0 | 1 | 1 | 1 | 1 | 1 |
| m4 | 1 | 0 | 0 | 0 | 0 | 0 |
| m5 | 1 | 0 | 1 | 0 | 0 | 1 |
| m6 | 1 | 1 | 0 | 0 | 0 | 0 |
| m7 | 1 | 1 | 1 | 0 | 0 | 1 |

### 6. Canonical Sum-of-Products (SOP) Summary
Reading rows where Y = 1 yields F(A, B, C) = Σ(1, 2, 3, 5, 7), simplifying cleanly back to Y = A'·B + C.""",
            ),
            _q(
                "Software Development Life Cycle (SDLC)",
                "Long",
                "Explain all phases of SDLC in detail with activities and deliverables.",
                """### 1. Introduction to SDLC
The Software Development Life Cycle (SDLC) is a structured, step-by-step framework followed by software engineering teams to plan, design, build, test, deploy, and maintain reliable software systems within budget and schedule.

### 2. Phase 1 & Phase 2: Planning & Requirement Analysis
- Planning & Feasibility: Project managers evaluate technical, economic, operational, and legal feasibility. Deliverable: Feasibility Study Report & Project Schedule.
- Requirement Analysis: Analysts interview stakeholders to gather all functional and non-functional expectations. Deliverable: Software Requirements Specification (SRS).

### 3. Phase 3: System Design
Architects convert the SRS into hardware/software blueprints including database schemas (ERDs), UI wireframes, flowcharts, and API specifications. Deliverable: System Design Document (SDD).

### 4. Phase 4: Implementation / Coding
Software engineers translate the SDD into executable source code using chosen programming languages (e.g., Python, Java, SQL) and coding standards. Deliverable: Compiled/Runnable Source Code & Version Control commits.

### 5. Phase 5: Testing & Quality Assurance
QA engineers verify functionality and fix defects using Unit Testing, Integration Testing, Black-Box, White-Box, and User Acceptance Testing (UAT). Deliverable: Test Cases & Bug-Free Release Candidate.

### 6. Phase 6 & Phase 7: Deployment & Maintenance
- Deployment: The verified software goes live in the production environment with user training and documentation.
- Maintenance: Ongoing corrective bug fixes, adaptive OS upgrades, perfective new features, and preventive refactoring keep the system healthy.

### 7. 3D SDLC Flow Diagram
[Diagram:sdlc]""",
            ),
            _q(
                "OSI & TCP/IP Networking Models",
                "Long",
                "Explain each layer of the OSI model in detail. For each layer, state its main function, one real-life analogy, and two protocols used.",
                """### 1. Overview of the OSI Reference Model
The Open Systems Interconnection (OSI) model, developed by ISO, standardizes network communication into 7 distinct hierarchical layers so hardware and software from different vendors can interoperate smoothly.

### 2. Upper Layers (Layers 7, 6, and 5)
- Layer 7 — Application: Provides direct network services to user apps. Analogy: Writing a letter in MS Word. Protocols: HTTP/HTTPS, DNS, SMTP.
- Layer 6 — Presentation: Handles translation, encryption (TLS/SSL), and compression. Analogy: Translating English into Urdu and sealing in an envelope. Protocols: SSL/TLS, JPEG/ASCII.
- Layer 5 — Session: Establishes, manages, and terminates communication dialogs/sessions. Analogy: Picking up and hanging up a phone call. Protocols: NetBIOS, RPC.

### 3. Transport & Network Layers (Layers 4 and 3)
- Layer 4 — Transport: Provides end-to-end delivery, segmentation, port addressing, and reliability. Analogy: Certified parcel tracking receipt. Protocols: TCP, UDP.
- Layer 3 — Network: Determines best logical path (routing) across multiple networks using IP addresses. Analogy: Postal sorting office reading city ZIP codes. Protocols: IPv4/IPv6, ICMP.

### 4. Lower Layers (Layers 2 and 1)
- Layer 2 — Data Link: Packages bits into frames, adds 48-bit MAC addresses, and detects link errors. Analogy: Writing the exact street house number for final local courier delivery. Protocols: Ethernet (IEEE 802.3), Wi-Fi (802.11), PPP.
- Layer 1 — Physical: Transmits raw 0s and 1s as electrical voltages, radio waves, or light pulses over media. Analogy: Highways, railway tracks, or telephone wires. Standards/Protocols: USB, DSL, Fiber Optics (RJ-45).

### 5. 3D OSI & TCP/IP Layer Stack Diagram
[Diagram:osi_tcpip]

### 6. Importance of Layering
Modular encapsulation isolates problems cleanly (e.g., upgrading Wi-Fi at Layers 1–2 requires zero changes to HTTP browsers at Layer 7).""",
            ),
            _q(
                "Software Development Life Cycle (SDLC)",
                "Long",
                "Describe the four types of software maintenance with examples.",
                """### 1. Introduction to Software Maintenance
Software maintenance is the final and longest phase of SDLC after deployment. Even well-tested programs require continuous updates due to newly discovered bugs, evolving user expectations, and changing hardware or OS platforms.

### 2. Type 1 — Corrective Maintenance
- Purpose: Identifies and repairs defects or bugs reported by users after the software goes live.
- Trigger: Unexpected crashes, wrong calculations, or UI glitches missed during testing.
- Example: Fixing a tax-rounding error in a payroll system or patching a mobile app crash on Android.

### 3. Type 2 — Adaptive Maintenance
- Purpose: Modifies software so it continues running properly when its external environment changes.
- Trigger: New operating system versions, updated database engines, hardware upgrades, or new government tax laws.
- Example: Updating an inventory application compiled for Windows 10 so it works smoothly on Windows 11 and modern cloud servers.

### 4. Type 3 — Perfective Maintenance
- Purpose: Improves performance, usability, or adds new functional features requested by customers after release.
- Trigger: User feedback or business expansion.
- Example: Adding Dark Mode, faster search indexing, or PDF report export to an existing College Attendance System.

### 5. Type 4 — Preventive Maintenance
- Purpose: Proactively inspects and refactors clean internal code and architecture before failures occur.
- Trigger: Accumulating technical debt or security audits.
- Example: Rewriting legacy database queries, patching outdated libraries, or adding input sanitization to block future security exploits.

### 6. Comparison Table
| Maintenance Type | Primary Goal | Real-World Example |
|---|---|---|
| Corrective | Fix active runtime bugs or wrong outputs | Patch division-by-zero crash in fee module |
| Adaptive | Keep running in new OS/hardware/laws | Update Windows 10 software for Windows 11 |
| Perfective | Improve speed, UX, or add new features | Add PDF export & charts to result portal |
| Preventive | Refactor & secure code before issues arise | Clean legacy SQL queries & update libraries |""",
            ),
        ],
        "extra_practice": [
            # Topic 1
            _q(
                "Analog, Digital Signals & Logic Gates",
                "Short",
                "Draw the symbol and truth table of a 2-input NOR gate.",
                """1. Definition: A NOR gate is a universal gate formed by an OR gate followed by a NOT inverter.
2. Boolean Expression: Y = (A + B)' (reads as NOT of A OR B).
3. Behavior Rule: Output Y is 1 ONLY when both inputs A = 0 and B = 0; otherwise 0.
4. Truth Table & Symbol:
[Diagram:nor_gate]
5. Practical Application: NOR gates build SR memory latches and active-low alarm circuits.""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Analog, Digital Signals & Logic Gates",
                "Short",
                "Write a Python program to print the truth table of AND, OR, and XOR gates.",
                """# 1. Print table header for binary gate outputs
print("A  B | AND | OR | XOR")
print("-----+-----+----+----")
# 2. Loop through binary values 0 and 1 for input A and input B
for a in (0, 1):
    for b in (0, 1):
        # 3. Compute bitwise/logical AND (&), OR (|), XOR (^)
        print(f"{a}  {b} |  {a & b}  | {a | b}  |  {a ^ b}")
# Sample Output: 0 0 -> 0 0 0 | 0 1 -> 0 1 1 | 1 0 -> 0 1 1 | 1 1 -> 1 1 0""",
                cat="Coding",
                marks=3,
                source_ref="Book Topic Coding Practice",
            ),
            _q(
                "Analog, Digital Signals & Logic Gates",
                "Short",
                "Write a Python program to check whether a number entered by the user is even or odd.",
                """# 1. Read an integer input from the user using input() and int()
n = int(input("Enter an integer: "))
# 2. Check divisibility by 2 using the modulus (%) operator
if n % 2 == 0:
    print(f"{n} is an EVEN number.")
else:
    print(f"{n} is an ODD number.")
# 3. Sample Run: Input = 14 -> Output: 14 is an EVEN number.""",
                cat="Coding",
                marks=3,
                source_ref="Book Activity 5 (Unit 1)",
            ),
            _q(
                "Analog, Digital Signals & Logic Gates",
                "Long",
                "Differentiate in detail between Analog and Digital systems and explain Analog-to-Digital Conversion (ADC) with a diagram.",
                """### 1. Introduction to Electronic Signal Systems
Modern engineering processes information in two primary forms: analog systems handling smooth physical waveforms, and digital systems operating on discrete binary digits (0 and 1).

### 2. Detailed Comparison Table (Analog vs Digital)
| Comparison Criterion | Analog Systems | Digital Systems |
|---|---|---|
| Signal Nature | Continuous smooth waveform | Discrete binary voltage steps (0/1) |
| Possible Values | Infinite values between limits | Fixed finite states (binary bits) |
| Noise Tolerance | Affected easily by noise/attenuation | Very high noise immunity |
| Data Precision | Limited by dial/needle reading | Exact multi-bit numeric accuracy |
| Power & Replicability | Degrades when copied; bulky hardware | Lossless copies; programmable chips |

### 3. Analog & Digital Waveforms with 3D ADC/DAC Flow
[Diagram:signal_waves]

### 4. Why Digital Systems Dominate
Digital CPUs compress files, detect bit errors via parity/checksums, encrypt communications, and run updated software without rewiring physical boards.

### 5. Steps of Analog-to-Digital Conversion (ADC)
1) Sampling: Measuring continuous analog wave voltage at regular time intervals.
2) Quantization: Rounding each sample to the nearest discrete voltage step level.
3) Encoding: Translating each quantized integer into binary bits (0s and 1s).

### 6. Practical Applications
Microphones, medical heart monitors, and IoT temperature probes use ADCs to feed analog reality into smartphones and computers.""",
                cat="Theory",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            # Topic 2
            _q("Boolean Algebra, Circuits & K-Map", "MCQ", "In Boolean algebra, the expression A + A' equals:", "(b) 1", ["0", "1", "A", "A'"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q("Boolean Algebra, Circuits & K-Map", "MCQ", "How many cells are in a 3-variable Karnaugh Map (K-Map)?", "(c) 8", ["4", "6", "8", "16"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q("Boolean Algebra, Circuits & K-Map", "MCQ", "According to De Morgan's Law, (A · B)' is equivalent to:", "(b) A' + B'", ["A' · B'", "A' + B'", "A + B", "A · B"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Boolean Algebra, Circuits & K-Map",
                "Short",
                "Simplify 3-Variable K-Map: F(A, B, C) = Σ(1, 3, 6, 7).",
                """1. Map Setup: A 3-variable K-Map uses 8 Gray-coded cells labeled A (0, 1) and BC (00, 01, 11, 10).
2. Plot Minterms: Place 1 at m1 (001), m3 (011), m6 (110), and m7 (111); place 0 elsewhere.
3. Group Adjacent Ones: Pair (m1, m3) in row A=0 and pair (m6, m7) in row A=1.
[Diagram:kmap_1367]
4. Extract Product Terms: Pair (m1, m3) eliminates B leaving A'·C; pair (m6, m7) eliminates C leaving A·B.
5. Simplified Boolean Output: F(A, B, C) = A'·C + A·B.""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Boolean Algebra, Circuits & K-Map",
                "Short",
                "Create a truth table for Y = A · B · C + A' · B.",
                """1. Input Space: 3 binary inputs (A, B, C) give 2^3 = 8 combinations from 000 to 111.
2. Evaluation Order: Compute NOT(A), Product 1 (A·B·C), Product 2 (A'·B), then OR them to Y.
3. 3D Logic Circuit & Connections:
[Diagram:truth_table_abc_apb]
4. Complete Truth Table:
| A | B | C | A·B·C | A'·B | Y = A·B·C + A'·B |
|---|---|---|---|---|---|
| 0 | 0 | 0 | 0 | 0 | 0 |
| 0 | 0 | 1 | 0 | 0 | 0 |
| 0 | 1 | 0 | 0 | 1 | 1 |
| 0 | 1 | 1 | 0 | 1 | 1 |
| 1 | 0 | 0 | 0 | 0 | 0 |
| 1 | 0 | 1 | 0 | 0 | 0 |
| 1 | 1 | 0 | 0 | 0 | 0 |
| 1 | 1 | 1 | 1 | 0 | 1 |
5. Active Rows Summary: Y = 1 ONLY for combinations 010 (m2), 011 (m3), and 111 (m7).""",
                cat="Theory",
                marks=3,
                source_ref="Book Activity (2027 Caliber)",
            ),
            _q(
                "Boolean Algebra, Circuits & K-Map",
                "Short",
                "Draw the logic circuit for Y = A · B + C.",
                """1. Input Pins: Three binary inputs A, B, and C enter from the left pins.
2. Stage 1 (AND Gate): Connect inputs A and B directly into a 2-input AND gate producing intermediate signal `A · B`.
3. Stage 2 (OR Gate): Route the AND gate output (`A · B`) to top OR pin and input C to bottom OR pin.
4. 3D Logic Circuit Diagram:
[Diagram:circuit_ab_plus_c]
5. Circuit Verification: Output Y equals 1 whenever C = 1 OR when both A = 1 and B = 1.""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Boolean Algebra, Circuits & K-Map",
                "Long",
                "State De Morgan's Theorems and verify both laws using truth tables and logic diagrams.",
                """### 1. Introduction to De Morgan's Laws
Formulated by mathematician Augustus De Morgan, these two dual laws simplify inverted Boolean expressions and show how NAND and NOR gates act as universal substitutes for AND/OR gates.

### 2. Statement of First Theorem
The complement of a logical sum equals the product of the individual complements: (A + B)' = A' · B'. In hardware terms, a NOR gate behaves identically to a Bubbled-AND gate.

### 3. Statement of Second Theorem
The complement of a logical product equals the sum of the individual complements: (A · B)' = A' + B'. In hardware terms, a NAND gate behaves identically to a Bubbled-OR gate.

### 4. Logic Circuit Equivalence Diagram (3D)
[Diagram:demorgan]

### 5. Verification Truth Table for First Law: (A + B)' = A' · B'
| A | B | A + B | (A + B)' | A' | B' | A' · B' | Result |
|---|---|---|---|---|---|---|---|
| 0 | 0 | 0 | 1 | 1 | 1 | 1 | LHS = RHS |
| 0 | 1 | 1 | 0 | 1 | 0 | 0 | LHS = RHS |
| 1 | 0 | 1 | 0 | 0 | 1 | 0 | LHS = RHS |
| 1 | 1 | 1 | 0 | 0 | 0 | 0 | LHS = RHS |

### 6. Verification Truth Table for Second Law: (A · B)' = A' + B'
| A | B | A · B | (A · B)' | A' | B' | A' + B' | Result |
|---|---|---|---|---|---|---|---|
| 0 | 0 | 0 | 1 | 1 | 1 | 1 | LHS = RHS |
| 0 | 1 | 0 | 1 | 1 | 0 | 1 | LHS = RHS |
| 1 | 0 | 0 | 1 | 0 | 1 | 1 | LHS = RHS |
| 1 | 1 | 1 | 0 | 0 | 0 | 0 | LHS = RHS |

### 7. Engineering Importance
Since every pair of columns matches row-for-row, both theorems are proven and enable engineers to reduce IC chip count using NAND/NOR conversions.""",
                cat="Theory",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            # Topic 3
            _q("Software Development Life Cycle (SDLC)", "MCQ", "Which testing method checks internal code paths and logic?", "(a) White box testing", ["White box testing", "Black box testing", "Alpha testing", "Beta testing"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Software Development Life Cycle (SDLC)",
                "Short",
                "What is an SRS document and in which SDLC phase is it created?",
                """1. Full Form: SRS stands for Software Requirements Specification.
2. SDLC Phase: It is authored and approved at the end of Phase 2 (Requirement Analysis).
3. Purpose: It acts as a formal contract between client and developers defining exact functional behaviors and performance constraints.
4. Contents: Includes user stories, system inputs/outputs, security standards, and non-functional targets (speed, uptime).
5. Role Later in SDLC: Design architects build blueprints from it, and QA testers write validation test cases directly against SRS items.""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Software Development Life Cycle (SDLC)",
                "Short",
                "Differentiate between Verification and Validation in software testing.",
                """| Criterion | Verification | Validation |
|---|---|---|
| Core Question | "Are we building the product right?" | "Are we building the right product?" |
| Activity Nature | Static reviews, walkthroughs, and code inspections (no execution) | Dynamic functional execution and live test runs |
| Reference Basis | Checked against SRS and system design blueprints | Tested against actual end-user needs and scenarios |
| SDLC Timing | Early across planning, design, and coding stages | After coding via System Testing and UAT |
| Defect Caught | Catches missing requirements and logic flaws cheaply | Exposes runtime crashes and usability gaps |""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            # Topic 4
            _q(
                "OSI & TCP/IP Networking Models",
                "Short",
                "Name the four layers of the TCP/IP model and one protocol used at each.",
                """1. Application Layer (Layer 4): Interfaces with user software; maps to OSI Layers 5–7. Protocols: HTTP, DNS, SMTP.
2. Transport Layer (Layer 3): Manages host-to-host delivery, ports, and congestion control. Protocols: TCP, UDP.
3. Internet Layer (Layer 2): Handles logical IP addressing and packet routing across routers. Protocols: IPv4, IPv6, ICMP.
4. Network Access / Link Layer (Layer 1): Moves frames over physical local hardware cables or Wi-Fi. Protocols: Ethernet (802.3), ARP, PPP.
5. Practical Summary: Together, these 4 layers power the modern global Internet and LANs.""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "OSI & TCP/IP Networking Models",
                "Long",
                "Compare the 7-layer OSI model with the 4-layer TCP/IP model and explain encapsulation.",
                r"""### 1. Introduction to Networking Models
Layered network models break complex digital communication into manageable protocols. The OSI model defines 7 theoretical layers, whereas TCP/IP is a practical 4-layer suite running the Internet.

### 2. Layer-by-Layer Mapping
| TCP/IP Layer | Mapped OSI Layer(s) | Primary Role & Protocols |
|---|---|---|
| 4. Application | 7. Application, 6. Presentation, 5. Session | User services, encryption, formatting (HTTP, DNS, SMTP) |
| 3. Transport | 4. Transport | End-to-end segments, ports, reliability (TCP, UDP) |
| 2. Internet | 3. Network | Logical IP addressing and router path selection (IP, ICMP) |
| 1. Network Access | 2. Data Link, 1. Physical | MAC framing and electrical/Wi-Fi bit signaling (Ethernet, Wi-Fi) |

### 3. Model Comparison Diagram (3D)
[Diagram:osi_tcpip]

### 4. Key Differences Between OSI and TCP/IP
| Aspect | OSI Model | TCP/IP Model |
|---|---|---|
| Number of Layers | 7 distinct theoretical layers | 4 practical layered groups |
| Standard Body | ISO (International Organization for Standardization) | DoD / IETF (Internet Engineering Task Force) |
| Design Approach | Model created first; protocols defined later | Working protocols built first; model written afterward |
| Strictness | Strictly separates services, interfaces, and protocols | Flexible loose coupling across upper layers |
| Usage Role | Teaching reference and troubleshooting guide | Actual protocol stack powering the modern Internet |

### 5. Data Encapsulation Process (Sender Side)
As application data moves downward from Layer 7 to Layer 1, each layer wraps a protocol header (PDU) around it:
Data -> Segment (TCP ports) -> Packet (IP header) -> Frame (MAC header + Trailer) -> Bits (wire signals).

### 6. Decapsulation Process (Receiver Side)
At the destination host, each layer strips and verifies its matching header from bottom up (Bits -> Frame -> Packet -> Segment -> Application Data).

### 7. Summary
Encapsulation isolates responsibilities cleanly while TCP/IP delivers scalable real-world connectivity.""",
                cat="Theory",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "OSI & TCP/IP Networking Models",
                "Short",
                "Write a Python program to validate whether an IPv4 address string has 4 octets between 0 and 255.",
                """# 1. Read dotted IPv4 string and split around '.'
ip_str = input("Enter IPv4 address: ").strip()
parts = ip_str.split(".")
# 2. Verify exactly 4 numeric octets, each within 0..255
is_valid = len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)
# 3. Print clear validation result
print("Result:", "Valid IPv4 Address" if is_valid else "Invalid IPv4 Address")
# Sample Run: 192.168.1.10 -> Valid IPv4 Address | 300.1.1.1 -> Invalid""",
                cat="Coding",
                marks=3,
                source_ref="Book Topic Coding Practice",
            ),
        ],
    },
    # =========================================================================
    # CHAPTER 2: COMPUTATIONAL THINKING & ALGORITHM
    # =========================================================================
    {
        "match_keywords": ("computational thinking", "algorithm"),
        "topics": [
            "Computational Thinking (Decomposition & Abstraction)",
            "Algorithms, Correctness & Efficiency",
            "Searching Algorithms (Linear & Binary Search)",
            "Sorting Algorithms (Bubble & Selection Sort)",
        ],
        "exercises": [
            # Ch 2 MCQs
            _q("Computational Thinking (Decomposition & Abstraction)", "MCQ", "Which strategy involves ignoring the brand of a kettle when learning how to make tea?", "(c) Abstraction", ["Decomposition", "Pattern Recognition", "Abstraction", "Sorting"]),
            _q("Sorting Algorithms (Bubble & Selection Sort)", "MCQ", "Bubble Sort is also commonly known as:", "(b) Ripple Sort", ["Linear Sort", "Ripple Sort", "Selection Sort", "Binary Sort"]),
            _q("Searching Algorithms (Linear & Binary Search)", "MCQ", "Which searching algorithm requires the data to be sorted before it can be used?", "(c) Binary Search", ["Linear Search", "Sequential Search", "Binary Search", "Bubble Search"]),
            _q("Sorting Algorithms (Bubble & Selection Sort)", "MCQ", "What is the main disadvantage of Selection Sort?", "(c) It must finish every loop even if the list is sorted", ["It uses extra RAM", "It is difficult to code", "It must finish every loop even if the list is sorted", "It only works on alphabetical data"]),
            _q("Algorithms, Correctness & Efficiency", "MCQ", "An algorithm is considered 'correct' if:", "(b) Its output matches expected outcomes for given inputs", ["It runs very fast", "Its output matches expected outcomes for given inputs", "It uses minimal memory", "It is written in a specific programming language"]),
            _q("Computational Thinking (Decomposition & Abstraction)", "MCQ", "What does the abbreviation CT stand for?", "(b) Computational Thinking", ["Computer Technology", "Computational Thinking", "Central Terminal", "Coding Technique"]),
            _q("Algorithms, Correctness & Efficiency", "MCQ", "Which operation is represented by MOD?", "(d) Finding the remainder after division", ["Multiplication", "Division", "Subtraction", "Finding the remainder after division"]),
            _q("Algorithms, Correctness & Efficiency", "MCQ", "In algorithms, what is the purpose of a PTR?", "(c) To track positions in an array", ["To store text data", "To perform calculations", "To track positions in an array", "To display output"]),
            _q("Algorithms, Correctness & Efficiency", "MCQ", "What does INT represent in an algorithm?", "(b) Integer", ["Internet", "Integer", "Interval", "Input"]),
            _q("Searching Algorithms (Linear & Binary Search)", "MCQ", "In the Binary Search algorithm, the abbreviations BEG, END, and MID represent:", "(b) Beginning, End, and Middle positions", ["Input, Process, and Output", "Beginning, End, and Middle positions", "First, Last, and Next values", "Start, Stop, and Result"]),
            # Ch 2 Fill in the Blanks (5 lines)
            _q(
                "Algorithms, Correctness & Efficiency",
                "Short",
                "Fill in the Blanks (Unit 2): (i) ____ is a step-by-step logical procedure to solve a problem. (ii) Sorting may be Ascending or ____. (iii) Algorithm is ____ and language-independent. (iv) ____ algorithm is designed to locate a specific element within list of data. (v) We measure any algorithm efficiency through ____ and ____ as resources.",
                """1. (i) Algorithm — finite sequence of clear instructions to solve a task.
2. (ii) Descending — ordering data from largest to smallest (A->Z or Z->A).
3. (iii) general / unambiguous — applicable across any programming language.
4. (iv) Searching — locates a target key and returns its position or Not Found.
5. (v) time, space — CPU execution time and memory storage required.""",
            ),
            # Ch 2 Short Questions (5+ points)
            _q(
                "Computational Thinking (Decomposition & Abstraction)",
                "Short",
                "Define pattern recognition.",
                """1. Definition: Pattern recognition is identifying recurring similarities, trends, structures, or behaviors shared within or across problems.
2. Why Used: Recognizing repeating patterns helps programmers generalize common logic instead of reinventing solutions from scratch.
3. Code Reusability: Common patterns naturally map into reusable Python loops and functions.
4. Real-Life Example: When designing fee invoices for multiple classes, noticing all classes share Tuition + Exam + Late Fine structure allows a single formula.
5. Computing Benefit: Speeds up problem-solving, shrinks code length, and reduces human mistakes.""",
            ),
            _q(
                "Computational Thinking (Decomposition & Abstraction)",
                "Short",
                "Explain the concept of decomposition.",
                """1. Definition: Decomposition breaks a large, complex problem into smaller, independent, manageable sub-problems.
2. Divide-and-Conquer Benefit: Small modules are far easier to understand, design, code, and debug individually.
3. Parallel Teamwork: Different developers can implement separate decomposed parts at the same time.
4. Example: A School Management System splits cleanly into Login, Attendance, Fee Billing, and Report Card Generation.
5. Final Integration: Once every sub-module is tested, combining them yields a reliable full solution.""",
            ),
            _q(
                "Algorithms, Correctness & Efficiency",
                "Short",
                "What is meant by correctness in problem-solving?",
                """1. Definition: An algorithm is correct if, for every valid input specification, it computes the exact expected output.
2. Partial Correctness: If the algorithm terminates, it produces the mathematically right answer (assumes termination).
3. Total Correctness: Combines partial correctness WITH guaranteed termination (no infinite loops on valid inputs).
4. Verification Methods: Checked via dry-run trace tables, boundary inputs (0, negative, empty list), and formal invariants.
5. Significance: Speed is useless if an algorithm outputs wrong marks or incorrect bank balances.""",
            ),
            _q(
                "Algorithms, Correctness & Efficiency",
                "Short",
                "Why is efficiency important in problem-solving?",
                """1. Definition: Efficiency measures how economically an algorithm uses computing resources, mainly CPU time and memory (RAM).
2. Time Complexity: Faster algorithms respond instantaneously even as dataset size N grows from 100 to millions.
3. Space Complexity: Memory-efficient solutions run smoothly on smartphones, IoT microcontrollers, and cloud servers at lower cost.
4. Algorithm Comparison: Binary Search O(log n) searches 1 million names in ~20 checks versus up to 1,000,000 checks in Linear Search O(n).
5. Real-World Impact: Determines battery life, server electricity bills, and real-time responsiveness in banking or navigation.""",
            ),
            _q(
                "Algorithms, Correctness & Efficiency",
                "Short",
                "What do you understand by clarity in problem-solving?",
                """1. Definition: Clarity means writing an algorithm with simple, precise, and unambiguous instructions that humans easily follow.
2. Clear Naming: Using meaningful variable names (total_marks instead of x1) makes intent obvious immediately.
3. Logical Flow: Avoiding tangled jumps and structuring code cleanly in Sequence, Selection, and Loop blocks.
4. Easier Debugging: Clear pseudocode or code lets teams spot logic mistakes during peer review quickly.
5. Maintainability: Future programmers can modify or extend software safely months or years later.""",
            ),
            # Ch 2 Detailed Questions (6-7 headings, 15-20+ lines)
            _q(
                "Algorithms, Correctness & Efficiency",
                "Long",
                "What is the difference between an algorithm and pseudocode?",
                """### 1. Overview of Problem Planning Tools
Before coding a software solution, programmers plan the solution method conceptually using algorithms, flowcharts, and pseudocode to catch logical errors early.

### 2. What is an Algorithm?
An algorithm is a well-defined, finite sequence of clear steps written in plain human language or mathematics to transform given inputs into desired outputs, independent of any software language.

### 3. What is Pseudocode?
Pseudocode is a structured, half-code notation combining plain English statements with standardized programming control keywords (IF/THEN/ELSE, WHILE, FOR, READ, PRINT).

### 4. Key Structural Differences Table
| Aspect | Algorithm | Pseudocode |
|---|---|---|
| Language Style | Plain human descriptive steps | Structured indented programming keywords |
| Variable Rules | Informal conceptual values | Explicit variables, counters, and loop bounds |
| Control Flow | Written as numbered sentences | Formal `IF/THEN/ELSE`, `FOR`, `WHILE` blocks |
| Target Audience | Non-programmers, clients, students | Software developers translating directly to code |
| Code Translation | Needs design refinement first | Converts nearly 1:1 into Python, C++, or Java |

### 5. Side-by-Side Example (Find Largest of Two Numbers)
Algorithm (Plain Steps):
Step 1: Start and obtain two numbers A and B.
Step 2: Compare whether A is greater than B.
Step 3: Print the larger number and Stop.

Pseudocode:
  BEGIN
    INPUT A, B
    IF A > B THEN PRINT A
    ELSE PRINT B
  END IF
  END

### 6. Advantages of Writing Both
Drafting an algorithm clarifies the goal while pseudocode refines loops and edge conditions before syntax debugging begins.

### 7. Summary Comparison
| Feature | Algorithm | Pseudocode |
|---|---|---|
| Format | Plain English steps | Structured control syntax |
| Readability | General / non-technical | Developer-ready blueprint |
| Execution | Cannot run directly | Translates 1:1 to Python |""",
            ),
            _q(
                "Computational Thinking (Decomposition & Abstraction)",
                "Long",
                "What is abstraction in an algorithm, and why is it used?",
                """### 1. Definition of Abstraction
Abstraction is a core pillar of Computational Thinking that hides unnecessary background details and highlights only the essential features needed to solve a specific problem.

### 2. Need for Abstraction
Real-world situations contain huge amounts of irrelevant complexity. Trying to model every physical property makes algorithms impossible to manage cleanly.

### 3. Diagram: Filtering Irrelevant Details (3D)
[Diagram:abstraction]

### 4. Practical Daily-Life Examples
- Metro Route Map: Shows only stations and line connections, hiding streets, buildings, and bus seat colors.
- Car Driving Interface: Driver uses steering wheel and pedals without needing to inspect fuel-injection formulas.

### 5. Examples in Computer Science
- Using `print()` or `sort()` in Python: Programmer calls a simple function without dealing with OS video memory or disk drivers.
- Student Record Table: Stores RollNo, Name, and Marks while ignoring student shoe size or hair color.

### 6. Benefits in Software Engineering
- Reduces mental workload so teams focus on high-level architecture.
- Creates modular, reusable functions and APIs across different projects.
- Simplifies long-term testing and updates cleanly.

### 7. Summary
Without abstraction, modern operating systems, databases, and mobile apps would be too complicated to build or maintain.""",
            ),
            _q(
                "Sorting Algorithms (Bubble & Selection Sort)",
                "Long",
                "Write the steps of the Selection Sort algorithm.",
                """### 1. Overview of Selection Sort
Selection Sort is an intuitive comparison-based sorting algorithm that repeatedly selects the smallest remaining element from the unsorted region and places it into its final sorted position at the front.

### 2. Core Principle
The array is conceptually split into two parts: a growing sorted prefix on the left, and a shrinking unsorted suffix on the right.

### 3. Diagram: Pass-by-Pass Sorting View (3D)
[Diagram:selection_sort]

### 4. Step-by-Step Algorithm (Ascending Order)
Step 1: Set outer index i = 0 and repeat while i < N - 1.
Step 2: Assume the minimum element is at min_idx = i.
Step 3: Scan remaining unsorted elements using j = i + 1 up to N - 1.
Step 4: If A[j] < A[min_idx], update min_idx = j.
Step 5: Swap A[i] and A[min_idx] so the smallest element sits at index i.
Step 6: Increment i by 1 and repeat until i == N - 1.

### 5. Working Python Implementation
  arr = [29, 10, 14, 37, 13]
  for i in range(len(arr) - 1):
      min_idx = i
      for j in range(i + 1, len(arr)):
          if arr[j] < arr[min_idx]:
              min_idx = j
      arr[i], arr[min_idx] = arr[min_idx], arr[i]
  print("Sorted:", arr)

### 6. Complexity & Key Limitation
Performs minimal swaps (at most N-1 swaps), useful when memory writes are expensive, but always takes O(N^2) comparisons even on an already sorted array.""",
                cat="Theory",
            ),
            _q(
                "Searching Algorithms (Linear & Binary Search)",
                "Long",
                "Write the steps of the Binary Search algorithm.",
                """### 1. Introduction to Binary Search
Binary Search is a fast Divide-and-Conquer searching technique that locates a target value (KEY) inside a **sorted** list by repeatedly halving the search interval.

### 2. Precondition
The input array/list MUST already be sorted in ascending (or descending) order before Binary Search can operate accurately.

### 3. Trace Diagram (Searching KEY = 27) (3D)
[Diagram:searching_trace]

### 4. Step-by-Step Binary Search Algorithm
Step 1: Initialize BEG = 0 and END = N - 1.
Step 2: Repeat Steps 3–5 while BEG <= END.
Step 3: Compute integer middle position MID = (BEG + END) // 2.
Step 4: If A[MID] == KEY, return MID (target found) and Stop.
Step 5: If KEY < A[MID], search left half (END = MID - 1); else search right half (BEG = MID + 1).
Step 6: If the loop exits because BEG > END, report "Target Not Found" (-1).

### 5. Working Python Code
  def binary_search(arr, key):
      beg, end = 0, len(arr) - 1
      while beg <= end:
          mid = (beg + end) // 2
          if arr[mid] == key:
              return mid
          elif key < arr[mid]:
              end = mid - 1
          else:
              beg = mid + 1
      return -1

### 6. Efficiency Analysis
Time complexity is O(log2 n): searching 1,000,000 sorted elements requires at most 20 comparisons, while space complexity is O(1).""",
                cat="Theory",
            ),
            _q(
                "Searching Algorithms (Linear & Binary Search)",
                "Long",
                "Which searching algorithm is best for large datasets? Explain your answer.",
                """### 1. Direct Conclusion
**Binary Search** is significantly better than Linear Search for large sorted datasets because it reduces the remaining search area by 50% on every single comparison.

### 2. How Linear Search Scales Poorly
Linear Search checks elements one-by-one starting from index 0. For N = 1,000,000 records, finding the last element or discovering absence requires 1,000,000 comparisons — O(n) time.

### 3. How Binary Search Achieves Speed
Binary Search jumps directly to MID = (BEG + END) // 2. Each step eliminates half the dataset cleanly in O(log2 n) time.

### 4. Growth Comparison Table
| Dataset Size (N) | Linear Search (Worst) | Binary Search (Worst) |
|---|---|---|
| 10 | 10 checks | 4 checks |
| 100 | 100 checks | 7 checks |
| 10,000 | 10,000 checks | 14 checks |
| 1,000,000 | 1,000,000 checks | 20 checks |

### 5. Search Space Elimination Diagram (3D)
[Diagram:searching_trace]

### 6. Practical Caveat (When Linear Wins)
If data is very small (< 20 items), unsorted, and searched only once, sorting first costs O(n log n), so a simple Linear Search is acceptable.

### 7. Summary
For databases, phone directories, and large repeated queries on sorted data, Binary Search delivers unmatched speed.""",
            ),
        ],
        "extra_practice": [
            _q("Computational Thinking (Decomposition & Abstraction)", "MCQ", "Breaking a large school management problem into Attendance, Fees, and Exams modules is called:", "(a) Decomposition", ["Decomposition", "Abstraction", "Sorting", "Iteration"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q("Computational Thinking (Decomposition & Abstraction)", "MCQ", "Which of the following is NOT one of the four pillars of Computational Thinking?", "(d) Compilation", ["Decomposition", "Pattern Recognition", "Abstraction", "Compilation"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Computational Thinking (Decomposition & Abstraction)",
                "Short",
                "Give one real-life example of Abstraction and one of Pattern Recognition.",
                """1. Abstraction Defined: Filtering out unnecessary complexity so only relevant properties remain.
2. Real-Life Abstraction Example: A driver operating a car dashboard sees speed and fuel level without viewing internal combustion sensors.
3. Pattern Recognition Defined: Spotting shared rules, recurring behaviors, or visual similarities across items.
4. Real-Life Pattern Recognition Example: Noticing that every odd decimal integer ends in 1, 3, 5, 7, or 9 allows instant odd-number detection.
5. Combined Value: Together they simplify complex real-world workflows into reusable algorithms.""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Computational Thinking (Decomposition & Abstraction)",
                "Long",
                "Explain the four pillars of Computational Thinking (Decomposition, Pattern Recognition, Abstraction, Algorithm Design) with a real-world example.",
                """### 1. Introduction to Computational Thinking (CT)
Computational Thinking (CT) is a structured problem-solving approach used to formulate complex challenges cleanly so both humans and computers can solve them effectively.

### 2. Pillar 1 — Decomposition
- Definition: Breaking a big, daunting system into smaller, independent parts that are easier to code and test.
- Example (College Attendance System): Split into Student Login, Daily Roll-Call, Monthly Calculation, and SMS Alert modules.

### 3. Pillar 2 — Pattern Recognition
- Definition: Identifying recurring similarities, formulas, or repeated structures across sub-problems.
- Example: Notice that computing 75% eligibility follows the identical ratio rule `(present / total) * 100` for every class and subject.

### 4. Pillar 3 — Abstraction
- Definition: Filtering out irrelevant details so only essential problem attributes remain visible.
- Example: Attendance reports store RollNo, Name, and DaysPresent while ignoring student height or home paint color.

### 5. Pillar 4 — Algorithm Design
- Definition: Writing exact step-by-step finite ordered rules for deterministic execution.
- Example: Read attendance count -> Calculate percentage -> If < 75 print Warning -> Save report.

### 6. CT Pillars Workflow Diagram (3D)
[Diagram:ct_pillars]

### 7. Conclusion
Applying all four CT pillars yields modular, bug-resistant, and reusable software solutions across engineering and everyday life.""",
                cat="Theory",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Algorithms, Correctness & Efficiency",
                "Long",
                "Explain the properties of a good algorithm (Finiteness, Definiteness, Input, Output, Effectiveness, Correctness, Efficiency, Clarity).",
                """### 1. Introduction
A well-engineered algorithm guarantees predictable, reliable behavior across hardware platforms regardless of which programming language later implements it.

### 2. Property 1 & 2 — Finiteness & Definiteness
- Finiteness: Every algorithm must always terminate after a finite number of steps (never hang in infinite loops).
- Definiteness: Every instruction must be clear and unambiguous with one exact interpretation.

### 3. Property 3 & 4 — Input & Output
- Input: Accepts zero or more well-defined inputs from the user, file, or sensor.
- Output: Produces at least one valid, measurable result corresponding to the inputs.

### 4. Property 5 — Effectiveness
Every operation must be basic and feasible enough to be carried out deterministically in finite time (no vague magic steps).

### 5. Property 6 — Correctness
Produces the exact right answer for every legal input (checked via both partial and total correctness criteria).

### 6. Property 7 & 8 — Efficiency & Clarity
- Efficiency: Uses minimal CPU time and RAM (measured via Time and Space Complexity).
- Clarity: Readable formatting, clear variable names, and clean logical flow.

### 7. Summary Checklist
A great algorithm satisfies all eight properties before code translation begins.""",
                cat="Theory",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Algorithms, Correctness & Efficiency",
                "Short",
                "Write a Python program to calculate the sum and average of N numbers entered by the user.",
                """# 1. Read how many numbers the user wants to enter
n = int(input("Enter count N: "))
total = 0.0
# 2. Loop N times and accumulate each numeric input
for i in range(1, n + 1):
    val = float(input(f"Enter number {i}: "))
    total += val
# 3. Compute average safely and display results
avg = total / n if n > 0 else 0
print(f"Total Sum = {total}, Average = {avg:.2f}")""",
                cat="Coding",
                marks=3,
                source_ref="Book Topic Coding Practice",
            ),
            _q("Searching Algorithms (Linear & Binary Search)", "MCQ", "In worst case, how many comparisons does Linear Search make on an array of 100 elements?", "(c) 100", ["1", "50", "100", "7"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Searching Algorithms (Linear & Binary Search)",
                "Short",
                "Differentiate between Linear Search and Binary Search (give 5 points).",
                """| Feature | Linear Search | Binary Search |
|---|---|---|
| Sorting Prerequisite | Works on both unsorted and sorted lists | Strictly requires a pre-sorted list |
| Search Mechanism | Checks elements sequentially from index 0 | Jumps to `MID` and halves remaining range |
| Time Complexity | Worst case `O(n)` linear comparisons | Worst case `O(log2 n)` logarithmic steps |
| Large Data Speed | Slow on millions of items (up to 1,000,000 checks) | Extremely fast (`<= 20` checks for 1,000,000 items) |
| Code Complexity | Simple single loop with one comparison | Uses three pointers (`BEG`, `END`, `MID`) |""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Searching Algorithms (Linear & Binary Search)",
                "Short",
                "Write a Python function to perform Linear Search and return the index of a target item (or -1).",
                """# 1. Define linear_search accepting array and target key
def linear_search(arr, key):
    # 2. Traverse index i and value val sequentially
    for i, val in enumerate(arr):
        if val == key:
            return i  # 3. Return index immediately if matched
    return -1         # 4. Return -1 if not found anywhere
# 5. Test the function with sample data
print("Found at index:", linear_search([14, 7, 23, 9], 23))""",
                cat="Coding",
                marks=3,
                source_ref="Book Topic Coding Practice",
            ),
            _q(
                "Searching Algorithms (Linear & Binary Search)",
                "Long",
                "Write a Python program to implement Binary Search on a sorted list and return the index of a target value.",
                """### 1. Problem Overview
This program implements Binary Search in Python on a sorted list to locate any user-specified integer key in logarithmic O(log n) time.

### 2. Core Algorithm Variables
- `beg`: Lower boundary index starting at `0`.
- `end`: Upper boundary index starting at `len(arr) - 1`.
- `mid`: Integer midpoint `(beg + end) // 2`.

### 3. Complete Python Code
  def binary_search(arr, target):
      beg, end = 0, len(arr) - 1
      while beg <= end:
          mid = (beg + end) // 2
          if arr[mid] == target:
              return mid
          elif target < arr[mid]:
              end = mid - 1
          else:
              beg = mid + 1
      return -1

  nums = [5, 12, 19, 27, 42, 60]
  key = int(input("Enter value to search: "))
  idx = binary_search(nums, key)
  print(f"Found at index {idx}" if idx != -1 else "Not found")

### 4. Step-by-Step Code Explanation
- The `while beg <= end` loop halts cleanly if search bounds cross.
- Floor division `// 2` guarantees an integer index without floating-point errors.

### 5. Sample Dry Run (target = 42)
Iteration 1: beg=0, end=5 -> mid=2 (19 < 42) -> beg=3.
Iteration 2: beg=3, end=5 -> mid=4 (42 == 42) -> returns 4!

### 6. Sample Output & Advantages
Input: 42 -> Output: `Found at index 4`. Fast, memory-free O(1) extra space.""",
                cat="Coding",
                marks=10,
                source_ref="Book Topic Coding Practice",
            ),
            _q("Sorting Algorithms (Bubble & Selection Sort)", "MCQ", "Which sorting algorithm repeatedly swaps adjacent elements if they are in the wrong order?", "(a) Bubble Sort", ["Bubble Sort", "Selection Sort", "Binary Sort", "Quick Search"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q("Sorting Algorithms (Bubble & Selection Sort)", "MCQ", "How many passes does Bubble Sort take at most to sort a list of 6 items?", "(b) 5", ["3", "5", "6", "36"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Sorting Algorithms (Bubble & Selection Sort)",
                "Short",
                "Differentiate between Bubble Sort and Selection Sort.",
                """| Feature | Bubble Sort | Selection Sort |
|---|---|---|
| Core Technique | Compares and swaps adjacent pairs repeatedly | Finds minimum in unsorted part and swaps once per pass |
| Total Swaps | High (many adjacent swaps inside each pass) | Minimal (at most 1 swap per pass; total `<= N - 1`) |
| Sorted Input Speed | Stops early in `O(n)` with swapped flag | Still completes full loops in `O(n^2)` time |
| Placement Order | Largest values bubble up to the end | Smallest values lock at the beginning |
| Best Use Case | Simple educational demonstrations & nearly sorted data | Preferred when memory writes/swaps are costly |""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Sorting Algorithms (Bubble & Selection Sort)",
                "Short",
                "Write a Python program to sort a list in ascending order using Selection Sort.",
                """# 1. Initialize sample unsorted integer list
arr = [29, 10, 14, 37, 13]
# 2. Outer loop advances the sorted boundary index i
for i in range(len(arr) - 1):
    min_idx = i
    # 3. Inner loop finds index of smallest element in unsorted slice
    for j in range(i + 1, len(arr)):
        if arr[j] < arr[min_idx]:
            min_idx = j
    # 4. Swap minimum element into position i
    arr[i], arr[min_idx] = arr[min_idx], arr[i]
# 5. Output -> Sorted: [10, 13, 14, 29, 37]
print("Sorted:", arr)""",
                cat="Coding",
                marks=3,
                source_ref="Book Topic Coding Practice",
            ),
            _q(
                "Sorting Algorithms (Bubble & Selection Sort)",
                "Long",
                "Write the Bubble Sort algorithm and a complete Python program to sort [45, 12, 88, 3, 27] in ascending order.",
                """### 1. Introduction to Bubble Sort (Ripple Sort)
Bubble Sort repeatedly walks through a list comparing adjacent pairs (A[j] and A[j+1]) and swapping them whenever they are out of order, pushing larger elements to the end like bubbles rising in water.

### 2. Step-by-Step Algorithm
Step 1: Let N be length of list A.
Step 2: Run outer loop pass i from 0 to N - 2.
Step 3: Run inner loop j from 0 to N - i - 2.
Step 4: If A[j] > A[j+1], swap A[j] and A[j+1].
Step 5: Stop early if an entire pass executes zero swaps.

### 3. Diagram: Pass 1 Adjacent Comparisons (3D)
[Diagram:bubble_sort]

### 4. Complete Python Program
  arr = [45, 12, 88, 3, 27]
  n = len(arr)
  for i in range(n - 1):
      swapped = False
      for j in range(0, n - i - 1):
          if arr[j] > arr[j + 1]:
              arr[j], arr[j + 1] = arr[j + 1], arr[j]
              swapped = True
      if not swapped:
          break
  print("Sorted List:", arr)

### 5. Sample Output
`Sorted List: [3, 12, 27, 45, 88]`

### 6. Complexity Summary
Best Case (already sorted with flag): O(n). Average & Worst Case: O(n^2) time, O(1) in-place memory.""",
                cat="Coding",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
        ],
    },
    # =========================================================================
    # CHAPTER 3: PROGRAMMING FUNDAMENTALS
    # =========================================================================
    {
        "match_keywords": ("programming fundamentals", "python"),
        "topics": [
            "Python Syntax, Variables & Data Types",
            "Operators (Arithmetic, Assignment & Bitwise)",
            "Selection (if, if-else & if-elif-else)",
            "Loops (while, for & do-while)",
            "Debugging & Errors in Python",
            "Python Coding Programs (BIEK Caliber)",
        ],
        "exercises": [
            # Ch 3 MCQs
            _q("Python Syntax, Variables & Data Types", "MCQ", "Which is the correct statement to insert Comments in Python code?", "(c) # This is comment", ["// This is comment", "/* This is comment*/", "# This is comment", "- - This is comment"], cat="Coding"),
            _q("Python Syntax, Variables & Data Types", "MCQ", "Which one is not a legal variable name?", "(d) my-var", ["_myvar", "my_var", "Myvar", "my-var"], cat="Coding"),
            _q("Selection (if, if-else & if-elif-else)", "MCQ", "Which one is the correct way to write if statement in Python?", "(a) if (condition):", ["if (condition):", "if(condition );", "if (1):", "none of these"], cat="Coding"),
            _q("Operators (Arithmetic, Assignment & Bitwise)", "MCQ", "____ is the operator can be used to compare two values?", "(b) ==", ["<>", "==", "><", "="], cat="Coding"),
            _q("Loops (while, for & do-while)", "MCQ", "____ loop is used when the number of iterations is known in advance.", "(c) For", ["While", "Do while", "For", "For each"], cat="Coding"),
            _q("Python Syntax, Variables & Data Types", "MCQ", "Which programming language is closest to binary (0s and 1s)?", "(c) Low Level language", ["High Level language", "Mid-Level Language", "Low Level language", "Script Language"]),
            _q("Python Syntax, Variables & Data Types", "MCQ", "Standard indentation in Python?", "(b) 4 spaces", ["2 spaces", "4 spaces", "6 spaces", "8 spaces"], cat="Coding"),
            _q("Python Syntax, Variables & Data Types", "MCQ", "____ data type does the input() function always return.", "(c) String", ["Int", "Float", "String", "Bool"], cat="Coding"),
            _q("Loops (while, for & do-while)", "MCQ", "____ statement exits a loop immediately.", "(c) Break", ["Pass", "Continue", "Break", "Exit"], cat="Coding"),
            _q("Operators (Arithmetic, Assignment & Bitwise)", "MCQ", "____ bitwise operator returns 1 only when BOTH bits are 1?", "(a) AND", ["AND", "OR", "NOT", "XOR"], cat="Coding"),
            # Ch 3 Fill in the Blanks (5 lines)
            _q(
                "Python Syntax, Variables & Data Types",
                "Short",
                "Fill in the Blanks (Unit 3): (i) Remarks or notes added for the developer in the source code are called ____. (ii) An identifier whose value can change during program execution is called a ____. (iii) A ____ cannot be used as a variable name in Python. (iv) The extension of Python source code files is ____. (v) The statement used to execute different blocks of code based on a condition in Python is called the ____ statement.",
                """1. (i) Comments — non-executable lines starting with `#` that explain code logic.
2. (ii) Variable — named memory reference holding mutable program values.
3. (iii) Keyword (reserved word) — special words like `if`, `for`, `class`, `while`.
4. (iv) .py — standard filename suffix for Python scripts (e.g., program.py).
5. (v) if / selection — tests a Boolean condition to decide code execution.""",
            ),
            # Ch 3 Short Questions (5+ lines each)
            _q(
                "Selection (if, if-else & if-elif-else)",
                "Short",
                "What is a selection statement? Differentiate between if, elif, and else with an example.",
                """1. Selection Defined: Executes code blocks conditionally based on Boolean True/False checks.

| Keyword | Role | Condition Check | Optional? | Example Use |
|---|---|---|---|---|
| `if` | Primary branch | First test evaluated | Mandatory | `if marks >= 80: print("A")` |
| `elif` | Alternate branches | Tested only if prior checks failed | Optional | `elif marks >= 60: print("B")` |
| `else` | Catch-all fallback | No condition; runs when all failed | Optional | `else: print("Needs work")` |

```python
marks = 78
if marks >= 80: print("Grade A")
elif marks >= 60: print("Grade B")
else: print("Needs Improvement")
```""",
                cat="Coding",
            ),
            _q(
                "Loops (while, for & do-while)",
                "Short",
                "What is the difference between a for loop and a while loop?",
                """| Feature | `for` Loop | `while` Loop |
|---|---|---|
| Iteration Type | Definite iteration over sequence / `range()` | Indefinite iteration while condition stays `True` |
| Counter Control | Updated automatically by `range()` or sequence | Must be updated manually inside loop body |
| When Known | Used when repetition count is known beforehand | Used for sentinel/input loops until user exits |
| Infinite Loop Risk | Very low (terminates when sequence finishes) | High if loop condition variable is never updated |
| Python Example | `for i in range(3): print(i)` | `k = 0; while k < 3: k += 1` |""",
                cat="Coding",
            ),
            _q(
                "Debugging & Errors in Python",
                "Short",
                "What are the three types of errors in Python? Define each in one line.",
                """1. Syntax Error: Occurs when code breaks Python grammar rules (such as a missing colon or unbalanced quote) before execution starts.
2. Runtime Error (Exception): Program starts normally but crashes mid-execution due to illegal operations like `10 / 0` (ZeroDivisionError) or invalid `int('abc')`.
3. Logical Error: Program runs completely without crashing, yet produces incorrect results due to flawed formulas or wrong operator order (e.g., `a + b / 2`).
4. Detection Timing: Syntax errors are caught by Python's parser immediately; Runtime/Logical errors surface only during testing or real use.
5. Prevention Tip: Validate user input with conditions and verify mathematical expressions with test cases.""",
                cat="Coding",
            ),
            _q(
                "Debugging & Errors in Python",
                "Short",
                "What is debugging? Explain the techniques used for debugging.",
                """1. Definition: Debugging is the systematic process of locating, diagnosing, and fixing syntax, runtime, and logical defects in a program.
2. Reading Tracebacks: Inspecting Python error reports from the bottom line up to identify exact exception type, message, and faulty line number.
3. Print-Statement Tracing: Inserting temporary `print("debug:", var)` checks to monitor variable states through loops and branches.
4. IDE Breakpoints & Step-Through: Pausing execution at specific lines in VS Code/IDLE to inspect memory values step-by-step.
5. Edge-Case Testing: Testing boundary inputs (0, negative values, empty strings) and breaking complex functions into small testable units.""",
            ),
            _q(
                "Python Syntax, Variables & Data Types",
                "Short",
                "Define following terms: (a) Sequence (b) Datatype (c) Repetition (d) Variable (e) Arithmetic Operator",
                """1. (a) Sequence: The default control flow where statements execute strictly one after another from top to bottom.
2. (b) Datatype: Classification defining what kind of value data holds (`int`, `float`, `str`, `bool`) and valid operations on it.
3. (c) Repetition: Control structure (`for` / `while` loop) that repeats a block of instructions multiple times until a stop condition occurs.
4. (d) Variable: Named identifier referring to a memory storage location whose value may change during program runtime.
5. (e) Arithmetic Operator: Mathematical symbols (`+`, `-`, `*`, `/`, `//`, `%`, `**`) used to compute numeric expressions.""",
            ),
            # Ch 3 Detailed Questions (6-7 headings, 15-20+ lines)
            _q(
                "Selection (if, if-else & if-elif-else)",
                "Long",
                "What are control structures in Python? Explain Sequence, Selection (if, if-else, if-elif-else, Nested if), and Repetition (for loop, while loop, Nested loop) with syntax and code examples for each.",
                """### 1. Definition of Control Structures
Control structures govern the execution path of a program rather than executing every statement blindly once. Python groups all flow logic into three paradigms: Sequence, Selection, and Repetition.

### 2. Sequence Control Structure
Executes statements strictly in linear top-to-bottom order without branching or skipping.
  a = 10
  b = 20
  print("Sum =", a + b)

### 3. Selection Control Structure (if / if-else / if-elif-else / Nested if)
Selects specific branches based on Boolean truth conditions:
  age, has_id = 19, True
  if age >= 18:
      if has_id:
          print("Eligible to Vote")
      else:
          print("Bring CNIC")
  elif age >= 15:
      print("Youth Register")
  else:
      print("Underage")

### 4. Repetition Control Structure (for & while Loops)
- `for` Loop: Repeats across a known count/iterable (`for i in range(1, 6):`).
- `while` Loop: Repeats while condition remains True (`while x > 0: x -= 1`).
- Nested Loop Example (3x3 Multiplication Matrix):
  for r in range(1, 4):
      for c in range(1, 4):
          print(r * c, end=" ")
      print()

### 5. Control Flow Diagram (3D)
[Diagram:control_flow]

### 6. Loop Control Keywords (break & continue)
`break` exits a loop immediately, whereas `continue` skips the rest of the current iteration and jumps to the next check.""",
                cat="Coding",
            ),
            _q(
                "Python Syntax, Variables & Data Types",
                "Long",
                "Explain variables and data types in Python. List all built-in data types with their names, type keywords, descriptions, and examples in the form of a table.",
                """### 1. What is a Variable?
A variable is a symbolic identifier bound to an object in memory. Python is dynamically typed, meaning variable types are inferred automatically upon assignment (`score = 95`).

### 2. Variable Naming Rules
- Must start with a letter (`a-z`, `A-Z`) or underscore (`_`).
- Can contain digits after the first character, cannot contain spaces or `-`, and cannot match reserved keywords.
- Identifiers are case-sensitive (`Age` differs from `age`).

### 3. Numeric & Boolean Core Types
- `int`: Arbitrary-precision whole numbers (`count = 42`, `-7`).
- `float`: Decimal real numbers (`pi = 3.14159`).
- `bool`: Logical truth values (`True` or `False`).

### 4. Sequence & Text Types
- `str`: Immutable sequence of characters enclosed in quotes (`city = "Karachi"`).
- `list`: Ordered, mutable collection (`marks = [80, 85, 90]`).
- `tuple`: Ordered, immutable collection (`coords = (10, 20)`).

### 5. Mapping & Set Types
- `dict`: Key-value associative mapping (`stu = {"name": "Ali", "age": 17}`).
- `set`: Unordered collection of unique elements (`unique_ids = {101, 102}`).

### 6. Built-in Data Types Summary Table
| Category | Keyword | Mutable | Example Code |
|---|---|---|---|
| Integer | `int` | No | `x = 2027` |
| Float | `float` | No | `price = 99.5` |
| String | `str` | No | `board = "BIEK"` |
| Boolean | `bool` | No | `passed = True` |
| List | `list` | Yes | `arr = [1, 2, 3]` |
| Tuple | `tuple` | No | `pair = (4, 5)` |
| Dictionary | `dict` | Yes | `rec = {"id": 1}` |
| Set | `set` | Yes | `tags = {"CS", "XI"}` |

### 7. Inspecting & Converting Types
Use `type(obj)` to inspect a variable's type and casting functions (`int()`, `float()`, `str()`) to convert safely.""",
                cat="Coding",
            ),
            _q(
                "Python Syntax, Variables & Data Types",
                "Long",
                "Describe input and output handling in Python. Explain the print() and input() functions with their syntax, purpose, and at least two code examples each.",
                """### 1. Introduction to Interactive I/O
Input and Output (I/O) functions allow Python programs to receive data from keyboard users and display formatted results back on screen.

### 2. The `input()` Function & Syntax
Syntax: `variable = input(prompt_string)`
Purpose: Pauses execution, shows an optional message, and ALWAYS returns the user's keyboard entry as a string (`str`).

### 3. Type Conversion with `input()`
For calculations, string input must be explicitly converted with `int()` or `float()`:
  name = input("Enter student name: ")
  marks = float(input("Enter obtained marks: "))
  print("Percentage =", (marks / 100) * 100)

### 4. Second `input()` Example (Reading Two Integers)
  a = int(input("First number: "))
  b = int(input("Second number: "))
  print("Product =", a * b)

### 5. The `print()` Function & Syntax
Syntax: `print(*objects, sep=' ', end='\\n')`
Purpose: Writes one or more expressions to console output, separating items by `sep` and finishing with `end`.

### 6. Two Examples of `print()` Formatting
Example 1 (Custom Separator & f-strings):
  print("2027", "05", "14", sep="-")     # Output: 2027-05-14
Example 2 (Custom End without Newline):
  print("Result:", end=" ")
  print(f"{a + b}")                      # Output: Result: 15

### 7. Common I/O Pitfall
Forgetting `int()` around `input()` causes `"5" + "3"` to concatenate into `"53"` instead of adding to `8`.""",
                cat="Coding",
            ),
            _q(
                "Operators (Arithmetic, Assignment & Bitwise)",
                "Long",
                "Explain all Arithmetic and Assignment Operators in Python with their symbols, purpose, examples, and results in tabular form. Also write a code example for each.",
                """### 1. Introduction to Python Operators
Operators are special symbols instructing the Python interpreter to compute values or update variables in memory.

### 2. Arithmetic Operators Overview
Arithmetic operators perform numeric calculations (`+`, `-`, `*`, `/`, `//`, `%`, `**`), following PEMDAS operator precedence.

### 3. Arithmetic Operators Table (a = 10, b = 3)
| Symbol | Name | Example | Result |
|---|---|---|---|
| `+` | Addition | `a + b` | `13` |
| `-` | Subtraction | `a - b` | `7` |
| `*` | Multiplication | `a * b` | `30` |
| `/` | Float Division | `a / b` | `3.3333...` |
| `//` | Floor Division | `a // b` | `3` |
| `%` | Modulus (Rem) | `a % b` | `1` |
| `**` | Exponentiation | `a ** b` | `1000` |

### 4. Arithmetic Code Example
  a, b = 10, 3
  print(a + b, a - b, a * b)
  print(a / b, a // b, a % b, a ** b)

### 5. Assignment & Compound Assignment Operators Table (Start x = 10)
| Symbol | Purpose | Equivalent | Sample Result |
|---|---|---|---|
| `=` | Simple Assignment | `x = 10` | `x = 10` |
| `+=` | Add and Assign | `x = x + 5` | `x = 15` |
| `-=` | Subtract and Assign | `x = x - 3` | `x = 12` |
| `*=` | Multiply and Assign | `x = x * 2` | `x = 24` |
| `/=` | Divide and Assign | `x = x / 4` | `x = 6.0` |
| `//=` | Floor Div and Assign | `x = x // 2` | `x = 3.0` |
| `%=` | Modulo and Assign | `x = x % 2` | `x = 1.0` |
| `**=` | Power and Assign | `x = x ** 3` | `x = 1.0` |

### 6. Assignment Operators Diagram (3D Evaluation Flow)
[Diagram:operators_eval]

### 7. Summary Code Demonstration
Compound operators like `count += 1` make loop accumulators shorter and cleaner.""",
                cat="Coding",
            ),
            _q(
                "Debugging & Errors in Python",
                "Long",
                "What is debugging in Python? Explain the types of errors in detail with code examples for each type. Also describe the technique of reading error messages (Tracebacks).",
                """### 1. Definition & Role of Debugging
Debugging is the process of systematically finding, analyzing, and eliminating programming defects so software executes reliably on all valid inputs.

### 2. Type 1 — Syntax Errors
Occur when grammar rules of Python are broken; the interpreter halts before executing line 1.
Example:
  if x > 5          # SyntaxError: expected ':'
      print(x)

### 3. Type 2 — Runtime Errors (Exceptions)
Valid syntax that crashes during execution due to impossible operations or missing data.
Example:
  num = int("xyz")  # ValueError: invalid literal
  res = 10 / 0      # ZeroDivisionError: division by zero

### 4. Type 3 — Logical Errors
No crash occurs, yet program produces wrong output due to incorrect reasoning.
Example:
  avg = 80 + 90 / 2  # Outputs 125.0 instead of (80 + 90) / 2 = 85.0!

### 5. How to Read Python Tracebacks (Bottom-Up Technique)
1) Start at the VERY LAST LINE: shows exact Error Class & explanation (e.g., `NameError: name 'totl' is not defined`).
2) Read one line upward: displays exact File path, Line Number, and offending expression (`File "app.py", line 12`).
3) Follow call frames upward if a function triggered the fault inside another helper function.

### 6. Systematic Debugging Tools
- `print()` logging before/after loops.
- VS Code / IDLE interactive Debugger with Breakpoints and Watch variables.
- Input validation and `try/except` checks for risky conversions.

### 7. Summary
Mastering Traceback reading turns cryptic red messages into pinpoint fix instructions.""",
                cat="Coding",
            ),
        ],
        "extra_practice": [
            _q(
                "Python Syntax, Variables & Data Types",
                "Short",
                "What is type casting in Python? Write an example converting string input into int and float.",
                """1. Definition: Type casting explicitly converts a value from one Python data type into another using built-in constructor functions.
2. Why Needed: Since `input()` always returns strings (`str`), numeric math requires converting text to numbers.
3. Common Functions: `int()` for integers, `float()` for decimals, `str()` for text, `bool()` for logical values.
4. Code Example:
   raw_marks = input("Enter marks: ")   # '85' (str)
   m_int = int(raw_marks)               # 85 (int)
   m_flt = float(raw_marks)             # 85.0 (float)
5. Output Check: print(m_int + 5, m_flt / 2) -> prints 90 42.5.""",
                cat="Coding",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Python Syntax, Variables & Data Types",
                "Short",
                "List five rules for naming valid variables (identifiers) in Python with examples.",
                """1. Starting Character: Identifier must begin with an alphabet letter (`a-z`, `A-Z`) or underscore (`_`), e.g., `_total`, `name1`.
2. No Leading Digit: Variables cannot start with digits (`1value` raises SyntaxError, whereas `value1` is valid).
3. Allowed Characters Only: Only letters, digits, and underscores are permitted; spaces and hyphens like `my-var` are illegal.
4. No Reserved Keywords: Built-in Python keywords (`if`, `while`, `for`, `True`, `import`) cannot be used as variable names.
5. Case Sensitivity: Uppercase and lowercase differ (`Marks`, `marks`, and `MARKS` represent three separate variables).""",
                cat="Coding",
                marks=3,
                source_ref="Book Topic Practice",
            ),
            _q("Operators (Arithmetic, Assignment & Bitwise)", "MCQ", "What is the output of `17 // 5` in Python?", "(b) 3", ["3.4", "3", "2", "5"], cat="Coding", source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q("Operators (Arithmetic, Assignment & Bitwise)", "MCQ", "Which operator raises a number to a power in Python?", "(c) **", ["^", "%", "**", "//"], cat="Coding", source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Operators (Arithmetic, Assignment & Bitwise)",
                "Short",
                "Differentiate between `/` and `//` operators in Python with an example.",
                """| Feature | True Division (`/`) | Floor Division (`//`) |
|---|---|---|
| Operation Name | Exact Floating-Point Division | Integer Quotient (Floor) Division |
| Return Data Type | Always returns `float` (e.g. `8 / 2` -> `4.0`) | Returns `int` for integer inputs (`8 // 2` -> `4`) |
| Decimal Handling | Keeps full fractional remainder (`7 / 2 == 3.5`) | Truncates down toward `-infinity` (`7 // 2 == 3`) |
| Negative Values | `-7 / 2 == -3.5` (exact decimal) | `-7 // 2 == -4` (floors downward) |
| Practical Example | Averages & percentages (`sum / n`) | Midpoint index in Binary Search (`(beg + end) // 2`) |""",
                cat="Coding",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Operators (Arithmetic, Assignment & Bitwise)",
                "Short",
                "Write a Python program to demonstrate &, |, ^, <<, and >> bitwise operators on a = 10 and b = 4.",
                """# 1. Assign binary equivalents: a = 10 (1010), b = 4 (0100)
a, b = 10, 4
# 2. Bitwise AND (&): 1010 & 0100 = 0000 (0)
print("AND (&):", a & b)
# 3. Bitwise OR (|): 1010 | 0100 = 1110 (14)
print("OR  (|):", a | b)
# 4. Bitwise XOR (^): 1010 ^ 0100 = 1110 (14)
print("XOR (^):", a ^ b)
# 5. Bitwise Left & Right Shift: 10 << 1 = 20, 10 >> 1 = 5
print("Left Shift (<< 1):", a << 1, "| Right Shift (>> 1):", a >> 1)""",
                cat="Coding",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Operators (Arithmetic, Assignment & Bitwise)",
                "Long",
                "Write a note on different bitwise operators available in Python (&, |, ^, ~, <<, >>) with examples and truth tables.",
                """### 1. Introduction to Bitwise Operators
Bitwise operators manipulate individual binary bits (0s and 1s) of integers directly inside CPU registers, making them fast and vital for low-level systems, masks, and embedded programming.

### 2. List of Six Bitwise Operators
- `&` (Bitwise AND): Output bit is 1 iff BOTH corresponding bits are 1.
- `|` (Bitwise OR): Output bit is 1 if AT LEAST ONE bit is 1.
- `^` (Bitwise XOR): Output bit is 1 when bits are DIFFERENT.
- `~` (Bitwise NOT / One's Complement): Flips every bit (`~x == -(x + 1)`).
- `<<` (Left Shift): Shifts bits left, multiplying by 2^n.
- `>>` (Right Shift): Shifts bits right, floor-dividing by 2^n.

### 3. Bitwise Truth Table (Single-Bit Rules)
| A | B | A & B | A OR B | A ^ B | ~A |
|---|---|---|---|---|---|
| 0 | 0 | 0 | 0 | 0 | -1 |
| 0 | 1 | 0 | 1 | 1 | -1 |
| 1 | 0 | 0 | 1 | 1 | -2 |
| 1 | 1 | 1 | 1 | 0 | -2 |

### 4. Binary Calculation Diagram (a = 10 = 1010, b = 4 = 0100) (3D)
[Diagram:bitwise]

### 5. Complete Python Code Example
  a, b = 10, 4
  print("AND:", a & b, "OR:", a | b, "XOR:", a ^ b)
  print("NOT ~a:", ~a, "LShift:", a << 1, "RShift:", a >> 1)

### 6. Real-World Applications
Used in network subnet masks (IPv4), permission flags, compression, cryptography, and IoT GPIO pin control.""",
                cat="Coding",
                marks=10,
                source_ref="BIEK Model Paper 2027 Caliber",
            ),
            _q("Loops (while, for & do-while)", "MCQ", "Which statement skips the rest of the current loop iteration and jumps to the next iteration?", "(b) continue", ["break", "continue", "pass", "return"], cat="Coding", source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Loops (while, for & do-while)",
                "Short",
                "Write a Python program using a for loop to print all even numbers from 2 to 20.",
                """# 1. Print section title
print("Even numbers from 2 to 20:")
# 2. Use range(start=2, stop=21, step=2) to visit even numbers directly
for num in range(2, 21, 2):
    # 3. Print each even value separated by a space
    print(num, end=" ")
# 4. Finish with clean newline
print()
# 5. Output: 2 4 6 8 10 12 14 16 18 20""",
                cat="Coding",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Loops (while, for & do-while)",
                "Long",
                "Write a Python program using a loop to check whether an entered integer is a Prime number.",
                """### 1. Definition of a Prime Number
A prime number is a natural integer greater than 1 that has exactly two positive divisors: 1 and itself (examples: 2, 3, 5, 7, 11, 13). Numbers like 1, 0, and negative values are NOT prime.

### 2. Optimization Rule
If an integer N has a divisor larger than sqrt(N), it must already have a paired factor <= sqrt(N). Thus checking factors from `2` up to `int(n ** 0.5)` is fast and sufficient.

### 3. Complete Python Program
  n = int(input("Enter an integer: "))
  if n <= 1:
      print(n, "is NOT a Prime number.")
  else:
      is_prime = True
      for i in range(2, int(n ** 0.5) + 1):
          if n % i == 0:
              is_prime = False
              break
      if is_prime:
          print(n, "is a PRIME number.")
      else:
          print(n, "is NOT a Prime number.")

### 4. Step-by-Step Code Walkthrough
- Guard `n <= 1` immediately catches 0, 1, and negatives.
- `break` halts the loop on the very first factor found, saving time on composite numbers.

### 5. Sample Dry Run (n = 29 vs n = 15)
- n = 29: Checks i = 2, 3, 4, 5 -> none divide 29 -> prints `29 is a PRIME number.`
- n = 15: At i = 3, `15 % 3 == 0` -> sets `is_prime = False` and breaks -> prints `15 is NOT a Prime number.`

### 6. Complexity Note
Loop runs at most sqrt(N) iterations, using O(1) extra variables.""",
                cat="Coding",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q("Debugging & Errors in Python", "MCQ", "Dividing a number by zero in Python produces which type of error?", "(b) Runtime Error (ZeroDivisionError)", ["Syntax Error", "Runtime Error (ZeroDivisionError)", "Logical Error", "Indentation Error"], cat="Coding", source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q("Debugging & Errors in Python", "MCQ", "Missing a colon `:` at the end of an `if` line causes a:", "(a) Syntax Error", ["Syntax Error", "Runtime Error", "Logical Error", "Semantic Warning"], cat="Coding", source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q("Debugging & Errors in Python", "MCQ", "A program runs without crashing but outputs the wrong formula answer. This is a:", "(c) Logical Error", ["Syntax Error", "Runtime Error", "Logical Error", "Name Error"], cat="Coding", source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Debugging & Errors in Python",
                "Short",
                "Find and explain the error in: `age = input('Age: '); print(age + 5)`. Write the corrected Python code.",
                """1. Error Identification: Running `age + 5` raises a Runtime Error (`TypeError: can only concatenate str (not 'int') to str`).
2. Root Cause: `input()` ALWAYS returns a text string (`str`), so adding an integer `5` is illegal in Python.
3. Corrected Code:
   age = int(input("Age: "))
   print("Age after 5 years =", age + 5)
4. Explanation of Fix: Wrapping `input()` in `int()` converts text digits like `'17'` into integer `17`.
5. Sample Output: Input = 17 -> Output = `Age after 5 years = 22`.""",
                cat="Coding",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Debugging & Errors in Python",
                "Long",
                "Explain exception handling in Python (`try`, `except`, `else`, `finally`) and how it helps prevent program crashes with code examples.",
                """### 1. Why Runtime Errors Crash Programs
Unhandled runtime exceptions (such as invalid non-numeric user input or ZeroDivisionError) immediately terminate programs, losing unsaved work and confusing users.

### 2. Purpose of `try / except` Blocks
Exception handling lets Python safely catch foreseeable runtime faults inside a `try` block and handle them gracefully inside `except`.

### 3. Flow Diagram of try/except/else/finally (3D)
[Diagram:try_except]

### 4. Complete Working Python Example
  try:
      a = int(input("Numerator: "))
      b = int(input("Denominator: "))
      ans = a / b
  except ValueError:
      print("Error: Please enter valid integers only.")
  except ZeroDivisionError:
      print("Error: Denominator cannot be zero.")
  else:
      print("Division Result =", ans)
  finally:
      print("Execution completed safely.")

### 5. Role of Each Clause
- `try`: Wraps risky statements (file reads, type casts, division).
- `except`: Handles targeted error names cleanly without crashing.
- `else`: Runs strictly when `try` succeeds cleanly.
- `finally`: Always executes (ideal for closing files or DB connections).

### 6. Sample Outcomes
Input `10` & `0` -> prints `Error: Denominator cannot be zero.` + `Execution completed safely.`""",
                cat="Coding",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q("Python Coding Programs (BIEK Caliber)", "MCQ", "What is the output of `for i in range(3): print(i, end=' ')`?", "(b) 0 1 2", ["1 2 3", "0 1 2", "0 1 2 3", "1 2"], cat="Coding", source_ref="BIEK 2027 Caliber"),
            _q("Python Coding Programs (BIEK Caliber)", "MCQ", "What is the output of `print(type(10 / 2))` in Python 3?", "(b) <class 'float'>", ["<class 'int'>", "<class 'float'>", "<class 'str'>", "<class 'bool'>"], cat="Coding", source_ref="BIEK 2027 Caliber"),
            _q("Python Coding Programs (BIEK Caliber)", "MCQ", "Which Python statement correctly reads an integer from the user?", "(c) x = int(input('Enter: '))", ["x = input.int('Enter: ')", "int x = input('Enter: ')", "x = int(input('Enter: '))", "x = scan(int)"], cat="Coding", source_ref="BIEK 2027 Caliber"),
            _q(
                "Python Coding Programs (BIEK Caliber)",
                "Short",
                "Write a program in Python that prints the multiplication table of a given number.",
                """# 1. Input integer number from the user
n = int(input("Enter table number: "))
# 2. Loop i from 1 to 10 inclusive using range(1, 11)
for i in range(1, 11):
    # 3. Multiply and display formatted table line
    print(f"{n} x {i} = {n * i}")
# 4. Sample Output for n = 5: 5 x 1 = 5 ... 5 x 10 = 50""",
                cat="Coding",
                marks=3,
                source_ref="BIEK Model Paper 2027 Caliber",
            ),
            _q(
                "Python Coding Programs (BIEK Caliber)",
                "Short",
                "Write a Python program that computes and prints the area of a triangle. [area = 1/2 * base * height]",
                """# 1. Accept base and height as floating-point numbers
base = float(input("Enter base of triangle: "))
height = float(input("Enter height of triangle: "))
# 2. Apply formula Area = 1/2 * base * height
area = 0.5 * base * height
# 3. Print formatted result to two decimals
print(f"Area of Triangle = {area:.2f}")
# Sample Run: base=10, height=6 -> Area of Triangle = 30.00""",
                cat="Coding",
                marks=3,
                source_ref="BIEK Model Paper 2027 Caliber",
            ),
            _q(
                "Python Coding Programs (BIEK Caliber)",
                "Short",
                "Write a program in Python to print the greater number among x, y, and z.",
                """# 1. Input three integer values x, y, and z
x = int(input("Enter x: "))
y = int(input("Enter y: "))
z = int(input("Enter z: "))
# 2. Compare using if / elif / else relational logic
if x >= y and x >= z:
    print("Greatest number is x =", x)
elif y >= x and y >= z:
    print("Greatest number is y =", y)
else:
    print("Greatest number is z =", z)
# Sample Run: 14, 29, 8 -> Greatest number is y = 29""",
                cat="Coding",
                marks=3,
                source_ref="BIEK Model Paper 2027 Caliber",
            ),
            _q(
                "Python Coding Programs (BIEK Caliber)",
                "Short",
                "Write a Python program to calculate the factorial of a positive integer using a while loop.",
                """# 1. Read non-negative integer n
n = int(input("Enter a positive integer: "))
fact = 1
i = 1
# 2. Multiply fact by i repeatedly until i > n
while i <= n:
    fact = fact * i
    i = i + 1
# 3. Print computed factorial (Sample Run: 5 -> Factorial = 120)
print(f"Factorial of {n} = {fact}")""",
                cat="Coding",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Python Coding Programs (BIEK Caliber)",
                "Long",
                "Write a Python program of an arithmetic calculator that takes two integer inputs and an operator choice (+, -, *, /) from the user.",
                """### 1. Program Objective
Build a clean menu-driven arithmetic calculator accepting two integers (`a`, `b`) and an operator (`+`, `-`, `*`, `/`), validating division-by-zero cleanly.

### 2. Design Flow Diagram (3D)
[Diagram:calc_flow]

### 3. Complete Python Code
  a = int(input("Enter first integer: "))
  b = int(input("Enter second integer: "))
  op = input("Choose operator (+, -, *, /): ").strip()

  if op == "+":
      print(f"{a} + {b} = {a + b}")
  elif op == "-":
      print(f"{a} - {b} = {a - b}")
  elif op == "*":
      print(f"{a} * {b} = {a * b}")
  elif op == "/":
      if b == 0:
          print("Error: Cannot divide by zero!")
      else:
          print(f"{a} / {b} = {a / b:.2f}")
  else:
      print("Invalid operator selected.")

### 4. Input Validation & Edge Handling
Using nested `if b == 0:` inside the `'/'` branch protects the program from crashing with `ZeroDivisionError`.

### 5. Sample Executions
- Input `12`, `4`, `*` -> `12 * 4 = 48`
- Input `15`, `0`, `/` -> `Error: Cannot divide by zero!`

### 6. Possible Extensions
Add `%` (modulus) and `**` (exponent) inside an infinite `while True` loop to perform repeated calculations.""",
                cat="Coding",
                marks=10,
                source_ref="Book Activity 1 (Unit 3)",
            ),
            _q(
                "Python Coding Programs (BIEK Caliber)",
                "Long",
                "Write a Python program simulating a basic ATM Machine (PIN verification, Check Balance, Deposit, Withdraw, Exit) using while loop and if/elif/else.",
                """### 1. Problem Specification
Simulate a secure Automated Teller Machine (ATM) allowing up to 3 PIN login attempts followed by a persistent banking menu supporting Balance Inquiry, Cash Deposit, Cash Withdrawal (checking sufficient funds), and Exit.

### 2. Logical Flow Diagram (3D)
[Diagram:atm_flow]

### 3. Complete Python Source Code
  pin = "1234"
  balance = 10000.0
  logged_in = False

  for attempt in range(3, 0, -1):
      entered = input("Enter 4-digit PIN: ")
      if entered == pin:
          logged_in = True
          break
      print(f"Wrong PIN. Attempts left: {attempt - 1}")

  if not logged_in:
      print("Card blocked due to 3 invalid attempts.")
  else:
      while True:
          print("\\n1. Check Balance  2. Deposit  3. Withdraw  4. Exit")
          choice = input("Select option (1-4): ")
          if choice == "1":
              print(f"Current Balance: Rs. {balance:.2f}")
          elif choice == "2":
              amt = float(input("Enter deposit amount: "))
              if amt > 0:
                  balance += amt
                  print(f"Deposited. New Balance: Rs. {balance:.2f}")
          elif choice == "3":
              amt = float(input("Enter withdrawal amount: "))
              if 0 < amt <= balance:
                  balance -= amt
                  print(f"Please collect cash. Balance: Rs. {balance:.2f}")
              else:
                  print("Invalid or insufficient balance.")
          elif choice == "4":
              print("Thank you for banking with us.")
              break
          else:
              print("Invalid menu selection.")

### 4. Security & Validation Highlights
- Limits PIN retries to 3 using a `for` loop.
- Guards withdrawals against overdraft or negative amounts.

### 5. Sample Session
PIN `1234` -> Option `2` (`2500`) -> Balance `12500.00` -> Option `4` Exits cleanly.""",
                cat="Coding",
                marks=10,
                source_ref="Book Activity 3 (Unit 3)",
            ),
        ],
    },
    # =========================================================================
    # CHAPTER 4: DATA AND ANALYSIS
    # =========================================================================
    {
        "match_keywords": ("data and analysis", "database"),
        "topics": [
            "Database Concepts, Keys & Referential Integrity",
            "Entity-Relationship (ER) Model & Relationships",
            "Database Objects (Tables, Forms, Queries & Reports)",
        ],
        "exercises": [
            # Ch 4 MCQs
            _q("Database Concepts, Keys & Referential Integrity", "MCQ", "Which of the following is a DBMS?", "(c) MS Access", ["MS Word", "MS Excel", "MS Access", "MS Paint"]),
            _q("Entity-Relationship (ER) Model & Relationships", "MCQ", "In an ER Model, a rectangle represents:", "(c) Entity", ["Attribute", "Relationship", "Entity", "Key"]),
            _q("Entity-Relationship (ER) Model & Relationships", "MCQ", "A one-to-many relationship means:", "(a) One record relates to many", ["One record relates to many", "Many to one only", "One to One", "None"]),
            _q("Database Objects (Tables, Forms, Queries & Reports)", "MCQ", "Which object is used to retrieve data?", "(c) Query", ["Table", "Form", "Query", "Report"]),
            _q("Database Objects (Tables, Forms, Queries & Reports)", "MCQ", "Which function calculates average?", "(c) Avg()", ["Sum()", "Count()", "Avg()", "Max()"]),
            _q("Database Concepts, Keys & Referential Integrity", "MCQ", "Which key uniquely identifies each record in a table?", "(b) Primary Key", ["Foreign Key", "Primary Key", "Alternate Key", "Candidate Key"]),
            _q("Entity-Relationship (ER) Model & Relationships", "MCQ", "Which relationship requires a junction table?", "(c) Many-to-Many", ["One-to-One", "One-to-Many", "Many-to-Many", "None"]),
            _q("Database Objects (Tables, Forms, Queries & Reports)", "MCQ", "Which database object provides a user friendly interface for data entry?", "(d) Form", ["Query", "Table", "Report", "Form"]),
            _q("Database Objects (Tables, Forms, Queries & Reports)", "MCQ", "Which chart is best used to show trends over time?", "(c) Line Chart", ["Pie Chart", "Bar Chart", "Line Chart", "Column Chart"]),
            _q("Database Objects (Tables, Forms, Queries & Reports)", "MCQ", "Which query operation combines records into categories for summarization?", "(c) Group by", ["Sorting", "Filtering", "Group by", "Validation"]),
            # Ch 4 Fill in the Blanks (5 lines)
            _q(
                "Database Concepts, Keys & Referential Integrity",
                "Short",
                "Fill in the Blanks (Unit 4): (i) In a relational database, a ____ key is used to establish a link between two tables by referring to the primary key of another table. (ii) If two entities are connected through an intermediate entity instead of directly, this usually indicates the resolution of a ____ relationship. (iii) When a record in one table is deleted and related records must also be removed automatically, this is controlled through ____ rules. (iv) A table created to resolve a many-to-many relationship is commonly referred to as a ____ table. (v) A candidate key that is not chosen as the primary key is known as ____.",
                """1. (i) Foreign — links child table rows back to a parent table's primary key.
2. (ii) Many-to-Many — split into two 1:M links via an associative entity.
3. (iii) Referential Integrity (Cascade Delete) — prevents dangling orphan records.
4. (iv) Junction — intermediate table holding both parent foreign keys.
5. (v) Alternate key — unique candidate attribute left unused as primary key.""",
            ),
            # Ch 4 Short Questions (5+ points/lines)
            _q(
                "Database Concepts, Keys & Referential Integrity",
                "Short",
                "Differentiate between a field and a record.",
                """| Feature | Field (Column) | Record (Row) |
|---|---|---|
| Structural Direction | Vertical column in a database table | Horizontal row spanning columns |
| Content Scope | Holds ONE attribute across all rows (e.g., `Name`) | Holds ALL attributes of one single entity instance |
| Data Typing | Every cell in one field shares one fixed data type | Contains mixed data types across its cells |
| Technical Term | Also called Attribute or Column | Also called Tuple or Row |
| Concrete Example | Column `Marks = [92, 85, 78]` | Row `{RollNo: 101, Name: "Ayesha", Marks: 92}` |""",
            ),
            _q(
                "Database Concepts, Keys & Referential Integrity",
                "Short",
                "What is referential integrity?",
                """1. Definition: Referential integrity is a relational constraint ensuring foreign key values in a child table ALWAYS match a valid existing primary key in the parent table (or are NULL).
2. Orphan Prevention: Blocks adding an Order for a CustomerID that does not exist in Customers, and stops accidental deletion of linked parent rows.
3. Cascade Update: Automatically updates child foreign keys if the parent primary key changes.
4. Cascade Delete: Automatically deletes dependent child records when the parent record is removed.
5. Database Reliability: Guarantees tables remain synchronized without broken cross-references.""",
            ),
            _q(
                "Database Concepts, Keys & Referential Integrity",
                "Short",
                "Explain the role of a Database Management System (DBMS).",
                """1. Definition: A DBMS (such as MS Access, MySQL, PostgreSQL, or SQLite) is system software that creates, maintains, secures, and queries organized databases.
2. Structured Storage: Organizes data cleanly inside related tables to minimize duplication (redundancy).
3. Query Processing: Allows instant searching, filtering, joining, and summarizing via SQL or visual query builders.
4. Security & Multi-User Access: Enforces user permissions, concurrent edits, and automatic backups/recovery.
5. Data Integrity: Enforces validation rules, data types, and primary/foreign key constraints automatically.""",
            ),
            _q(
                "Entity-Relationship (ER) Model & Relationships",
                "Short",
                "Explain a one-to-many relationship with an example.",
                """1. Definition: In a One-to-Many (1:M) relationship, one record in Table A can link to zero, one, or multiple records in Table B, while each record in Table B links back to ONLY ONE record in Table A.
2. Relational Implementation: Created by placing Table A's Primary Key as a Foreign Key column inside Table B.
3. Real-Life Example: One `Department` (e.g., Computer Science) has many `Students`, whereas each student belongs to one home department.
4. 3D ER Representation:
[Diagram:er_one_many]
5. Importance: 1:M is the most common database relationship, preventing repetitive parent information.""",
            ),
            _q(
                "Database Objects (Tables, Forms, Queries & Reports)",
                "Short",
                "Define data visualization and give one example.",
                """1. Definition: Data visualization is the graphical representation of numeric tables and analytical results using visual elements like charts, plots, and dashboards.
2. Purpose: Translates huge columns of raw digits into instant human understanding of trends, outliers, and comparisons.
3. Common Chart Types: Bar/Column charts for category comparison, Pie charts for percentage share, Line charts for trends over time.
4. Real-Life Example: Plotting a Line Chart of a college's annual pass percentage from 2021 to 2027 to spot improvement immediately.
5. Tools Used: MS Excel, MS Access Reports, Google Sheets, and Python Matplotlib.""",
            ),
            # Ch 4 Detailed Questions (6-7 headings, 15-20+ lines)
            _q(
                "Database Concepts, Keys & Referential Integrity",
                "Long",
                "Define data and information with examples. Also explain the concept of a database and its advantages.",
                """### 1. Definition of Data
Data refers to raw, unorganized facts, figures, characters, or measurements collected from observations that carry little meaning alone (e.g., `78, 92, 65, "Ali"`).

### 2. Definition of Information
Information is processed, organized, and contextualized data that guides human decision-making (e.g., `"Class Average = 78.3%, Highest Scorer = Ali with 92%"`).

### 3. Data Processing Flow Diagram (3D)
[Diagram:db_processing]

### 4. Concept of a Database
A database is a structured, centralized collection of logically related tables stored electronically so applications can insert, retrieve, update, and analyze facts efficiently.

### 5. Major Advantages Over Flat Files
- Minimal Redundancy: Central tables eliminate repeated storage of the same address/phone across departments.
- Data Consistency: Updating a student phone number once updates every view immediately.
- Strong Security: Role-based passwords restrict confidential salary or exam scores.

### 6. Multi-User Sharing & Backup
Multiple users query records concurrently without overwriting edits, protected by automated crash recovery and transaction logs.

### 7. Real-World Applications
Used across Board Examinations (BIEK), Banking ATMs, Hospital Patient Records, Airlines, and NADRA Citizen Registries.""",
            ),
            _q(
                "Database Concepts, Keys & Referential Integrity",
                "Long",
                "What is a Database Management System (DBMS)? Explain its functions and advantages.",
                """### 1. Definition of a DBMS
A Database Management System (DBMS) is specialized software acting as an intermediary between users/applications and physical stored database files (examples: MS Access, MySQL, Oracle, SQLite).

### 2. DBMS Architecture Diagram (3D)
[Diagram:dbms_arch]

### 3. Function 1 & 2 — Data Definition & Storage Management
Defines schemas, table columns, data types, and primary/foreign key rules (DDL), then manages efficient disk indexing and file storage transparently.

### 4. Function 3 & 4 — Query Manipulation & Retrieval
Processes SELECT/INSERT/UPDATE/DELETE queries and aggregate functions (`Sum`, `Avg`, `Count`, `Group By`) within milliseconds.

### 5. Function 5 & 6 — Security, Concurrency & Recovery
Verifies user logins, locks rows safely during simultaneous edits, enforces Referential Integrity, and supports automated rollback/backup recovery after power loss.

### 6. Advantages of Using a DBMS
- Reduces data duplication and inconsistent records.
- Provides Data Independence (changing storage layout doesn't break user reports).
- Enforces enterprise-wide data validation rules automatically.

### 7. Summary
A DBMS transforms chaotic folders of spreadsheets into a single reliable, fast, and auditable source of truth.""",
            ),
            _q(
                "Entity-Relationship (ER) Model & Relationships",
                "Long",
                "Explain the Entity-Relationship (ER) Model. Define entities, attributes, and relationships with suitable examples.",
                """### 1. Introduction to the ER Model
Proposed by Peter Chen, the Entity-Relationship (ER) Model is a high-level conceptual blueprint used before database creation to map real-world objects, their properties, and how they connect.

### 2. Component 1 — Entity (Rectangle)
An Entity is any distinguishable real-world person, place, object, or event about which data is stored (e.g., `Student`, `Course`, `Teacher`). Drawn as a **Rectangle**.

### 3. Component 2 — Attributes (Oval / Ellipse)
Attributes describe characteristics or fields belonging to an Entity (e.g., `RollNo` [underlined Primary Key], `Name`, `DOB`). Drawn as **Ovals**.

### 4. Component 3 — Relationships (Diamond)
Relationships show logical associations linking entities (e.g., Student `Enrolls_In` Course, Teacher `Teaches` Subject). Drawn as **Diamonds**.

### 5. ER Model Symbols Diagram (3D)
[Diagram:er_model]

### 6. Cardinality Types (1:1, 1:M, M:N)
- One-to-One (1:1): One Principal heads One College.
- One-to-Many (1:M): One Teacher teaches Many Classes.
- Many-to-Many (M:N): Many Students enroll in Many Courses (resolved via a Junction Table).

### 7. Importance in Design
Drawing an ER Diagram prevents schema bugs, clarifies foreign keys, and verifies requirements with stakeholders before writing SQL.""",
            ),
        ],
        "extra_practice": [
            _q("Database Concepts, Keys & Referential Integrity", "MCQ", "Which rule prevents deleting a parent record if related child records still exist (unless cascaded)?", "(c) Referential Integrity", ["Normalization", "Redundancy", "Referential Integrity", "Data Mining"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q("Entity-Relationship (ER) Model & Relationships", "MCQ", "In an ER diagram, an oval shape represents an:", "(b) Attribute", ["Entity", "Attribute", "Relationship", "Table"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Entity-Relationship (ER) Model & Relationships",
                "Short",
                "Give one real-world example each of One-to-One (1:1) and Many-to-Many (M:N) relationships.",
                """1. One-to-One (1:1) Defined: Each record in Table A matches at most ONE record in Table B, and vice versa.
2. 1:1 Real-World Example: `Citizen` <-> `CNIC_Card` (each citizen possesses one unique CNIC number, and each CNIC belongs to one citizen).
3. Many-to-Many (M:N) Defined: Multiple records in Table A link to multiple records in Table B in both directions.
4. M:N Real-World Example: `Students` <-> `Subjects` (one student studies Computer, Physics, and Math; each subject is studied by many students).
5. Database Implementation Note: M:N requires a third Junction Table (`Enrollments`) holding both Foreign Keys.""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Entity-Relationship (ER) Model & Relationships",
                "Short",
                "Why is a junction table needed in a Many-to-Many relationship?",
                """1. Relational Table Limit: Relational database tables cannot store multiple foreign key values cleanly inside a single cell (violates normalization).
2. Junction Table Role: An intermediate linking table (Associative Entity) sits between the two parent entities to bridge them cleanly.
3. Splitting Logic: It converts one complex M:N relationship into TWO clean One-to-Many (1:M) relationships pointing toward the junction table.
4. Composite Structure: Its columns combine the Primary Keys of both parent tables as Foreign Keys (e.g., `Enrollments(StudentID, CourseID, Grade)`).
5. 3D Junction Table Diagram:
[Diagram:er_junction]""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Entity-Relationship (ER) Model & Relationships",
                "Long",
                "Explain all three types of Database Relationships (One-to-One, One-to-Many, Many-to-Many) with real-life examples and ER diagrams.",
                """### 1. Introduction to Database Relationships
In a relational database, tables do not exist in isolation. Relationships connect matching keys across tables so data remains modular, normalized, and free of redundant copies.

### 2. Type 1 — One-to-One (1:1) Relationship
Each row in Entity A corresponds to at most one row in Entity B, and vice versa.
Example: One Student has exactly one Library Smart Card; each card belongs to one Student.

### 3. Type 2 — One-to-Many (1:M) Relationship
One record in the parent table links to many records in the child table, implemented by copying Parent Primary Key into Child as a Foreign Key.
Example: One Teacher advises many Students; each Student has one primary advisor.

### 4. Type 3 — Many-to-Many (M:N) Relationship
Multiple records in Entity A relate to multiple records in Entity B. Requires a Junction Table to decompose into two 1:M links.
Example: Authors and Books (one author writes many books; one book may have multiple co-authors).

### 5. ER Diagrams for All Three Cardinalities (3D)
[Diagram:er_11_1m_mn]

### 6. Role of Foreign Keys & Referential Integrity
Foreign keys bind child rows to parent keys while Referential Integrity prevents invalid IDs or broken relationships.

### 7. Summary
Choosing the right cardinality prevents duplicate data and powers fast multi-table SQL joins.""",
                cat="Theory",
                marks=10,
                source_ref="BIEK Model Paper 2027 Caliber",
            ),
            _q(
                "Database Objects (Tables, Forms, Queries & Reports)",
                "Short",
                "Differentiate between a Form and a Report in MS Access.",
                """| Feature | MS Access Form | MS Access Report |
|---|---|---|
| Core Purpose | Interactive screen data entry and record editing | Formatted printable viewing and result summaries |
| Data Access Direction | Two-way Read/Write updates to tables | Strictly Read-Only formatted output snapshot |
| Interface Controls | Navigation buttons, dropdowns, textboxes, validation | Grouped tables, totals, headers, charts, page numbers |
| Primary Users | Clerks, operators, teachers entering marks | Principals, managers, parents receiving mark sheets |
| Summary Calculations | Individual field validation rules | Group totals (`Sum()`, `Avg()`, `Count()`) for PDF/paper |""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Database Objects (Tables, Forms, Queries & Reports)",
                "Long",
                "Explain the four major database objects (Tables, Forms, Queries, Reports) and how they work together in an examination system.",
                """### 1. Introduction to MS Access Database Objects
A relational DBMS like MS Access unites storage, input interfaces, question logic, and formal printouts into four tightly integrated database objects.

### 2. Object 1 — Tables (Foundation Storage)
- Store raw facts inside structured rows (records) and columns (fields).
- Enforce field data types, Primary Keys, and Foreign Keys (e.g., `Students`, `Marks` tables).

### 3. Object 2 — Forms (Data Entry UI)
- Sit on top of Tables to provide clean, user-friendly data-entry screens for clerks.
- Enforce validation checks so invalid marks or broken keys cannot be saved accidentally.

### 4. Object 3 — Queries (Search & Calculation Engine)
- Retrieve matching records across related tables and sort student ranks instantly.
- Compute aggregate statistics (`Avg()`, `Max()`, `Count()`, `Group By`) to spot top scorers or fail cases.

### 5. Object 4 — Reports (Formal Printable Output)
- Format data pulled from Tables or Queries into headers, page numbers, grouped subtotals, and charts.
- Export official PDF mark sheets and principal summary ledgers cleanly.

### 6. Object Workflow Diagram (Examination System) (3D)
[Diagram:db_objects]

### 7. Conclusion
Combining Tables, Forms, Queries, and Reports gives colleges accurate data capture alongside one-click result publication.""",
                cat="Theory",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Database Objects (Tables, Forms, Queries & Reports)",
                "Short",
                "Write a Python program using SQLite to create a Student table and insert 2 records.",
                """# 1. Import Python's built-in sqlite3 database module
import sqlite3
# 2. Open an in-memory SQLite database connection and cursor
conn = sqlite3.connect(":memory:")
cur = conn.cursor()
# 3. Create Student table with primary key and columns
cur.execute("CREATE TABLE Student (id INTEGER PRIMARY KEY, name TEXT, marks INT)")
# 4. Insert two student records safely
cur.execute("INSERT INTO Student VALUES (1, 'Sara', 92), (2, 'Ahmed', 85)")
# 5. Query and display all rows -> [(1, 'Sara', 92), (2, 'Ahmed', 85)]
print(cur.execute("SELECT * FROM Student").fetchall())""",
                cat="Coding",
                marks=3,
                source_ref="Book Topic Coding Practice",
            ),
            _q(
                "Database Concepts, Keys & Referential Integrity",
                "Long",
                "Write a Python SQLite program creating Department (parent) and Student (child with FOREIGN KEY) tables, inserting records, and querying joined results.",
                """### 1. Problem Overview
Demonstrate a One-to-Many (1:M) relational database in Python using built-in `sqlite3`, enforcing Referential Integrity via `PRAGMA foreign_keys = ON` and executing an `INNER JOIN`.

### 2. Schema Relationship Diagram (3D)
[Diagram:db_schema_fk]

### 3. Complete Python Code
  import sqlite3

  conn = sqlite3.connect(":memory:")
  conn.execute("PRAGMA foreign_keys = ON")

  conn.execute("CREATE TABLE Dept (id INTEGER PRIMARY KEY, name TEXT)")
  conn.execute(
      "CREATE TABLE Stu (id INTEGER PRIMARY KEY, name TEXT, "
      "dept_id INTEGER REFERENCES Dept(id))"
  )

  conn.execute("INSERT INTO Dept VALUES (1, 'Computer Science'), (2, 'Pre-Eng')")
  conn.execute("INSERT INTO Stu VALUES (101, 'Ali', 1), (102, 'Hina', 1)")

  rows = conn.execute(
      "SELECT Stu.id, Stu.name, Dept.name FROM Stu "
      "JOIN Dept ON Stu.dept_id = Dept.id"
  ).fetchall()

  for r in rows:
      print(r)

### 4. Explanation of Key Statements
- `PRAGMA foreign_keys = ON`: Turns on strict Referential Integrity so an invalid `dept_id` (e.g., 99) is rejected cleanly.
- `JOIN Dept ON Stu.dept_id = Dept.id`: Links each student row to its matching department name.

### 5. Expected Output
`(101, 'Ali', 'Computer Science')`
`(102, 'Hina', 'Computer Science')`""",
                cat="Coding",
                marks=10,
                source_ref="Book Topic Coding Practice",
            ),
            _q("Database Objects (Tables, Forms, Queries & Reports)", "Short", "What is a Query in a database and name three aggregate functions used in queries?", """1. Query Definition: A Query is a database request object used to search, filter, sort, join, and summarize records from one or more tables.
2. Filtering Capability: Allows criteria such as `Marks >= 80` or `City = 'Karachi'` without manually scanning rows.
3. Aggregate Functions: Queries compute statistical summaries over grouped records.
4. Three Common Aggregates: (a) `Sum()` adds numeric fields, (b) `Avg()` calculates mean value, and (c) `Count()` tallies matching rows.
5. Advantage: Queries always display live, up-to-date data directly from tables without copying records.""", cat="Theory", marks=3, source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Database Objects (Tables, Forms, Queries & Reports)",
                "Long",
                "Write a Python SQLite program demonstrating Query filtering (WHERE) and aggregate calculations (COUNT, AVG, MAX) on a Marks table.",
                """### 1. Problem Purpose
Illustrate how database queries automate filtering and analytics (`COUNT`, `AVG`, `MAX`) on student examination records using Python's `sqlite3`.

### 2. Query Processing Overview
Instead of writing manual `for` loops in application memory, SQL lets the database engine compute totals, pass counts, and top scores directly.

### 3. Complete Python Program
  import sqlite3

  db = sqlite3.connect(":memory:")
  db.execute("CREATE TABLE Results (roll INT PRIMARY KEY, name TEXT, score INT)")
  db.executemany(
      "INSERT INTO Results VALUES (?, ?, ?)",
      [(1, "Zain", 88), (2, "Sana", 95), (3, "Bilal", 35), (4, "Maha", 74)],
  )

  passed = db.execute("SELECT name, score FROM Results WHERE score >= 40").fetchall()
  stats = db.execute("SELECT COUNT(*), AVG(score), MAX(score) FROM Results").fetchone()

  print("Passing Students:", passed)
  print(f"Total Students: {stats[0]} | Class Avg: {stats[1]:.1f} | Highest: {stats[2]}")

### 4. SQL Clause Breakdown
- `WHERE score >= 40`: Filters out failing records.
- `COUNT(*)`: Counts rows in table.
- `AVG(score)` / `MAX(score)`: Computes numeric average and highest score in one pass.

### 5. Sample Output
`Passing Students: [('Zain', 88), ('Sana', 95), ('Maha', 74)]`
`Total Students: 4 | Class Avg: 73.0 | Highest: 95`""",
                cat="Coding",
                marks=10,
                source_ref="Book Topic Coding Practice",
            ),
        ],
    },
    # =========================================================================
    # CHAPTER 5: APPLICATION OF COMPUTER SCIENCE
    # =========================================================================
    {
        "match_keywords": (
            "application of computer science",
            "application and impacts",
            "applications and impacts",
            "impacts of computing",
        ),
        "topics": [
            "Internet of Things (IoT), Sensors & Actuators",
            "Artificial Intelligence (AI) & Data Analytics",
            "Information Reliability & Assistive Technologies",
        ],
        "exercises": [
            # Ch 5 MCQs
            _q("Internet of Things (IoT), Sensors & Actuators", "MCQ", "A smartwatch records heart rate and sends it to a mobile phone. Which technology is mainly used here?", "(b) Internet of Things", ["Word Processing", "Internet of Things", "Printing Technology", "Analog Technology"]),
            _q("Internet of Things (IoT), Sensors & Actuators", "MCQ", "In a smart irrigation system, which device checks whether the soil is dry or wet?", "(b) Sensor", ["Actuator", "Sensor", "Monitor", "Smart hearing aid"]),
            _q("Artificial Intelligence (AI) & Data Analytics", "MCQ", "A school removes duplicate student records while preparing examination results. Which step of Data Analytics is this?", "(c) Data cleaning", ["Data collection", "Data visualization", "Data cleaning", "Data storage"]),
            _q("Information Reliability & Assistive Technologies", "MCQ", "Which of the following is a primary source of information?", "(b) Interview", ["Textbook", "Interview", "Dictionary", "Summary website"]),
            _q("Information Reliability & Assistive Technologies", "MCQ", "A student uses an unknown website without an author name or references. This source is likely to be:", "(c) Unreliable", ["Reliable", "Primary", "Unreliable", "Official"]),
            _q("Information Reliability & Assistive Technologies", "MCQ", "Which technology supports people with hearing, vision, learning, or movement difficulties?", "(c) Assistive technology", ["Gaming technology", "Chatboard technology", "Assistive technology", "Antivirus technology"]),
            _q("Internet of Things (IoT), Sensors & Actuators", "MCQ", "Which of the following is an actuator in a smart water system?", "(b) Water valve", ["Soil moisture sensor", "Water valve", "Temperature sensor", "Camera sensor"]),
            _q("Information Reliability & Assistive Technologies", "MCQ", "Which type of source usually provides summarized information for quick reference?", "(c) Tertiary source", ["Primary source", "Secondary source", "Tertiary source", "Unverified source"]),
            _q("Artificial Intelligence (AI) & Data Analytics", "MCQ", "Which method is used to present data through charts and graphs?", "(d) Data visualization", ["Data collection", "Data storage", "Data cleaning", "Data visualization"]),
            _q("Information Reliability & Assistive Technologies", "MCQ", "Which assistive technology converts on-screen text into speech?", "(a) Screen reader", ["Screen reader", "Smart meter", "Motion sensor", "Water pump"]),
            # Ch 5 Fill in the Blanks (5 lines)
            _q(
                "Internet of Things (IoT), Sensors & Actuators",
                "Short",
                "Fill in the Blanks (Unit 5): (i) A ____ detects changes such as temperature, movement, light, or soil moisture. (ii) An ____ performs a physical action, such as opening a valve or switching on a fan. (iii) Correcting duplicate, missing, or incorrect records is called data ____. (iv) An interview is an example of a ____ source of information. (v) Screen readers and hearing aids are examples of ____ technologies.",
                """1. (i) Sensor — hardware input device converting physical environment signals into data.
2. (ii) Actuator — output component carrying out physical motion or control.
3. (iii) cleaning — removing duplicates, typos, and invalid fields before analysis.
4. (iv) Primary — original firsthand observation or direct human account.
5. (v) Assistive — hardware/software empowering users with disabilities.""",
            ),
            # Ch 5 Short Questions (5+ points/lines)
            _q(
                "Artificial Intelligence (AI) & Data Analytics",
                "Short",
                "How does Artificial Intelligence help a mobile phone recognize a user's face?",
                """1. Image Capture: The phone's front camera and infrared depth sensors capture a 2D/3D map of the user's face.
2. Landmark Extraction: AI Computer Vision identifies key geometric landmarks (distance between eyes, nose bridge shape, jawline contour).
3. Mathematical Vector: Features are turned into a numeric facial signature (embedding).
4. Pattern Comparison: The neural network compares this live signature against the encrypted template stored during phone setup.
5. Secure Unlock: If similarity crosses the security threshold (even with glasses or varied lighting), the AI authorizes instant device unlock.""",
            ),
            _q(
                "Internet of Things (IoT), Sensors & Actuators",
                "Short",
                "What is the difference between a sensor and an actuator?",
                """| Feature | Sensor (Input) | Actuator (Output) |
|---|---|---|
| System Role | Measures and senses physical environment conditions | Executes physical motion, flow, or mechanical action |
| Signal Conversion | Physical quantity (heat, moisture, light) -> digital signal | Electrical control command -> physical force or action |
| Data Direction | Sends telemetry INWARD to microcontroller / cloud | Receives commands OUTWARD from microcontroller / cloud |
| Decision Trigger | Reads raw reality continuously (no decision making) | Acts ONLY when processor triggers ON/OFF command |
| Real Examples | Soil moisture probe, DHT11 temp sensor, PIR motion sensor | Solenoid water valve, DC motor fan, smart lock, pump |""",
            ),
            _q(
                "Information Reliability & Assistive Technologies",
                "Short",
                "How does cloud computing support students and teachers in Pakistan?",
                """1. Shared Access Anywhere: Teachers upload PDF notes, assignments, and slides to cloud LMS portals so students across cities/villages download them anytime.
2. Cost Savings: Students use modest smartphones or shared lab PCs without needing expensive personal hard drives or paid local software.
3. Real-Time Collaboration: Classmates edit shared reports and slides simultaneously using Google Docs or Microsoft 365.
4. Safe Automatic Backups: Exam records and study folders stay protected against local PC theft, viruses, or hard-drive failure.
5. Remote Learning Equity: Supports online video lectures and virtual board preparation even during weather closures.""",
            ),
            _q(
                "Information Reliability & Assistive Technologies",
                "Short",
                "What problems can occur if people become overdependent on technology?",
                """1. Reduced Critical Thinking: Over-reliance on instant search engines or AI answers weakens independent analysis, memory, and mental math skills.
2. Physical Health Strain: Prolonged screen exposure causes eye strain, neck/back pain, sleep disruption, and sedentary lifestyles.
3. Social & Emotional Isolation: Excessive social media replaces real-world family interaction and can heighten anxiety.
4. System Vulnerability: When internet, electricity, or cloud portals go down, overdependent organizations halt completely.
5. Privacy & Security Risks: Blindly trusting apps exposes personal location, photos, and banking data to cyber threats.""",
            ),
            _q(
                "Information Reliability & Assistive Technologies",
                "Short",
                "Why are communication and problem-solving skills important for future computing careers?",
                """1. Understanding Real Problems: Programmers must analyze ambiguous client complaints and break them down logically before writing a single line of code.
2. Team Collaboration: Modern AI, IoT, and web apps are built by multi-person teams sharing specs, code reviews, and sprints.
3. Non-Technical Explanation: Engineers must explain security trade-offs and project timelines simply to doctors, farmers, or principals.
4. Debugging Together: Clear communication speeds up diagnosing bugs and documenting software cleanly.
5. Career Growth: While coding tools automate syntax, strong problem-solving and human communication set standout professionals apart.""",
            ),
            # Ch 5 Detailed Questions (6-7 headings, 15-20+ lines)
            _q(
                "Internet of Things (IoT), Sensors & Actuators",
                "Long",
                "Explain how IoT components work together in a smart irrigation system for a farmer in Sindh. Include sensors, actuators, connectivity, data processing, and user interface in your answer.",
                """### 1. Introduction to Smart Agriculture in Sindh
Water scarcity and intense heat make precision irrigation crucial across Sindh's wheat, rice, cotton, and mango farms. An Internet of Things (IoT) smart irrigation system automates watering from real-time soil data rather than fixed guesswork.

### 2. Component 1 — Sensors (Field Perception)
- Soil moisture sensors, DHT11 temperature probes, and humidity sensors monitor crop root zones continuously.
- Convert physical soil dryness and weather conditions into calibrated digital signals.

### 3. Component 2 — Connectivity (Communication Link)
- An ESP32 / Arduino microcontroller with GSM/SIM or Wi-Fi transceiver collects sensor telemetry.
- Uploads readings wirelessly over cellular 4G or LoRaWAN links to a remote cloud server.

### 4. Component 3 — Data Processing & Decision Logic
- Cloud rules or edge logic compare live moisture against safe crop thresholds (`if moisture < 30% and weather != rain`).
- Prevent daytime over-watering and trigger scheduled pump automation cleanly.

### 5. Component 4 — Actuators (Physical Action)
- Electric relay switches power up motorized tubewell pumps and open solenoid canal valves automatically.
- Shut water supply down immediately the moment target soil saturation is reached.

### 6. Component 5 — User Interface (Farmer Mobile App)
A smartphone dashboard displays live moisture per crop zone, water saved, pump status, and allows manual remote override in Urdu/Sindhi/English.

### 7. Smart Irrigation IoT Architecture Diagram (3D)
[Diagram:iot_irrigation]""",
            ),
            _q(
                "Artificial Intelligence (AI) & Data Analytics",
                "Long",
                "A college wants to improve its examination result system. Explain how Data Analytics can help from data collection to data visualization.",
                """### 1. Need for Data Analytics in Colleges
Manual paper registers hide failure patterns until after final board results. Data Analytics transforms raw attendance sheets and test scores into actionable early academic insights.

### 2. Stage 1 — Data Collection
- Gather structured marks from monthly quizzes, pre-boards, and computer lab practicals alongside daily attendance logs.
- Centralize all student cohorts inside a validated digital table keyed by roll number.

### 3. Stage 2 — Data Cleaning
- Audit raw sheets to eliminate duplicate roll numbers and fix typos in subject codes.
- Standardize missing entries (`0` vs `Absent`) so class averages and failure counts remain accurate.

### 4. Stage 3 — Data Analysis & Modeling
- Calculate subject pass percentages, mean scores, and topic-wise error rates across teachers and sections.
- Flag at-risk learners automatically whenever test grades drop consecutively.

### 5. Stage 4 — Data Visualization
- Render clear Bar Charts comparing Computer Science vs Physics pass percentages across sections.
- Display Line Graphs tracking monthly progress and Pie Charts showing A-1 to Fail grade bands.

### 6. Data Analytics Pipeline Diagram (3D)
[Diagram:analytics_pipeline]

### 7. Tangible College Benefits
Teachers spot weak topics (such as K-Maps or Python Loops) months before annual BIEK exams and schedule targeted remedial coaching early.""",
            ),
            _q(
                "Information Reliability & Assistive Technologies",
                "Long",
                "A student finds information from a social media post and an official government website. Explain how the student should decide which source is more reliable.",
                """### 1. The Challenge of Online Information Evaluation
Anyone can publish viral claims online within seconds. Academic and research work requires separating trustworthy verified facts from rumors and clickbait.

### 2. Criteria 1 — Official Source & Domain Authority
An official government website (such as `.gov.pk`, `.edu.pk`, `biek.edu.pk`) undergoes legal oversight and accountability, whereas anonymous social media pages face zero verification checks.

### 3. Criteria 2 — Author Credentials & Attribution
Check whether a qualified subject expert, ministry, or academic organization puts its name and contact details behind the article.

### 4. Criteria 3 — Supporting Evidence & References
Trustworthy pages cite primary data, official circulars, timestamps, and peer-reviewed publications; viral posts rely on emotional headlines without citations.

### 5. Criteria 4 — Publication Date & Currency
Verify that dates match the active year/curriculum (e.g., confirming 2027 New Book guidelines rather than outdated 2020 notices).

### 6. Reliability Evaluation Checklist Table
| Check Dimension | Social Media Post | Official Gov/Edu Portal |
|---|---|---|
| Identity | Often anonymous/unverified | Named board/ministry |
| Evidence | Unsupported opinions | Signed circulars / PDFs |
| Accuracy | Prone to edited rumors | Legally audited facts |

### 7. Conclusion
The student should trust the official government website, verify dates carefully, and cross-check any remaining doubts against textbooks or primary documents.""",
            ),
            _q(
                "Information Reliability & Assistive Technologies",
                "Long",
                "Analyze the positive and negative impacts of computing.",
                """### 1. Introduction to Computing in Society
Rapid advances in personal computers, high-speed internet, Artificial Intelligence (AI), and IoT touch nearly every classroom, hospital, factory, and household worldwide.
Understanding both positive transformations and emerging harms is essential for ethical citizenship in Pakistan and globally.

### 2. Positive Impact 1 — Education & Accessibility
- Digital textbooks, LMS portals, and coding sandboxes provide quality learning anywhere regardless of location.
- Assistive screen readers, captions, and voice typing empower differently abled students to study independently.

### 3. Positive Impact 2 — Healthcare, Science & Agriculture
- Telemedicine links rural districts with specialist doctors while AI medical imaging flags diseases early.
- Precision IoT soil moisture sensors and smart drip irrigation conserve scarce freshwater across farms.

### 4. Positive Impact 3 — Commerce & Productivity
Instant digital banking, mobile wallets, cloud collaboration, and e-commerce automate repetitive paperwork and expand youth remote entrepreneurship.

### 5. Negative Impact 1 — Privacy, Cybercrime & Misinformation
- Weak passwords, phishing scams, ransomware, and data breaches threaten citizens' finances and institutional servers.
- Deepfakes and unverified viral social posts spread medical or civic misinformation rapidly.

### 6. Negative Impact 2 — Health, Dependency & Digital Divide
- Prolonged screen glare causes eye strain, neck fatigue, sleep disruption, and sedentary lifestyles.
- Unequal internet access widens opportunity gaps while heavy automation disrupts routine clerical jobs.

### 7. Balanced Conclusion
Maximizing benefits while limiting risks demands strong cybersecurity habits, digital literacy education, and responsible computing ethics.""",
            ),
            _q(
                "Artificial Intelligence (AI) & Data Analytics",
                "Long",
                "Discuss the career opportunities related to AI, IoT, Data Analytics, and Assistive Technologies in Pakistan. What skills should students develop for these careers?",
                """### 1. Emerging Computing Landscape in Pakistan
Pakistan's IT export industry, banking fintech sector, smart agriculture startups, and freelance economy are expanding rapidly beyond basic web design into specialized high-impact technologies.

### 2. Career Track 1 — Artificial Intelligence & Machine Learning Engineer
Builds computer vision, Urdu/English chatbots, recommendation tools, and predictive fraud detection systems for fintechs and global remote teams.

### 3. Career Track 2 — IoT & Embedded Systems Specialist
Designs smart irrigation sensors for Sindh/Punjab farms, factory automation monitors, and smart energy meters for power utilities.

### 4. Career Track 3 — Data Analyst / BI Specialist
Transforms sales, telecom, education, and hospital logs into clean spreadsheets, SQL queries, and visual executive dashboards.

### 5. Career Track 4 — Accessibility & Assistive Tech Developer
Designs localized Urdu screen readers, voice-controlled smart aids, and accessible mobile apps empowering millions of differently abled citizens.

### 6. Essential Technical & Soft Skills to Build
- Core Technical: Python programming, SQL databases, Data Analytics & visualization, basic electronics/sensors, and Boolean logic.
- Essential Human Skills: Structured problem-solving (CT), ethical reasoning, digital research literacy, and clear written/spoken English communication.

### 7. Actionable Student Roadmap
Start practicing Python mini-projects, participate in college coding contests, learn SQLite/Excel analytics, and build small real-world portfolio projects.""",
            ),
        ],
        "extra_practice": [
            _q("Internet of Things (IoT), Sensors & Actuators", "MCQ", "Which component sends IoT sensor data from a smart home to a cloud server?", "(c) Connectivity (Wi-Fi / GSM)", ["Actuator", "Mechanical gear", "Connectivity (Wi-Fi / GSM)", "Printer"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Internet of Things (IoT), Sensors & Actuators",
                "Short",
                "List the five main components of an IoT system.",
                """1. Sensors: Input devices detecting physical quantities such as temperature, light, motion, or soil moisture.
2. Actuators: Output mechanisms executing physical changes like opening valves, spinning fans, or sounding alarms.
3. Connectivity: Communication channels (Wi-Fi, Bluetooth, 4G/GSM, LoRa) linking field devices to servers.
4. Data Processing / Cloud Engine: Software analyzing sensor streams against rules and thresholds to generate decisions.
5. User Interface (UI): Mobile apps or web dashboards letting humans monitor alerts and control devices remotely.""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Internet of Things (IoT), Sensors & Actuators",
                "Short",
                "Write a Python program that simulates a smart irrigation controller turning a water pump ON when soil moisture < 30%.",
                """# 1. Read live soil moisture sensor percentage
moisture = int(input("Enter soil moisture sensor reading (%): "))
threshold = 30
# 2. Evaluate decision rule against safe crop threshold
if moisture < threshold:
    # 3. Trigger pump actuator ON if soil is dry
    print(f"Soil moisture {moisture}% < {threshold}% -> Water Pump Actuator: ON")
else:
    # 4. Keep pump OFF to conserve water
    print(f"Soil moisture {moisture}% sufficient -> Water Pump Actuator: OFF")""",
                cat="Coding",
                marks=3,
                source_ref="Book Topic Coding Practice",
            ),
            _q(
                "Internet of Things (IoT), Sensors & Actuators",
                "Long",
                "Explain the architecture and real-world applications of Internet of Things (IoT) across Healthcare, Smart Homes, and Agriculture with a diagram.",
                """### 1. Definition of Internet of Things (IoT)
IoT refers to a global network of everyday physical objects embedded with sensors, microcontrollers, software, and internet connectivity so they collect and exchange data automatically.

### 2. Core Four-Layer IoT Architecture
- Sensing Layer: Temperature, heart-rate, and soil sensors capture physical metrics.
- Network Layer: Wi-Fi, Bluetooth, or cellular GSM uploads telemetry.
- Processing/Cloud Layer: Filters noise, triggers automated rules, and stores logs.
- Application/Actuation Layer: Drives physical valves/alarms and displays mobile dashboards.

### 3. IoT System Diagram (3D)
[Diagram:iot_irrigation]

### 4. Application 1 — Healthcare (Wearables & Remote Care)
Smartwatches track continuous ECG heart rhythms, blood oxygen, and alert doctors automatically during emergencies.

### 5. Application 2 — Smart Homes & Cities
Automated thermostats cut electricity waste, smart streetlights dim on empty roads, and motion cameras alert homeowners.

### 6. Application 3 — Precision Agriculture
Drip valves irrigate crops strictly when soil sensors detect dryness, saving water and boosting harvests.

### 7. Security Challenges
Weak default passwords and unencrypted Wi-Fi require regular firmware updates and strong device authentication.""",
                cat="Theory",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q("Artificial Intelligence (AI) & Data Analytics", "MCQ", "Which branch of computing enables machines to learn patterns from data without explicit step-by-step rules?", "(b) Machine Learning / AI", ["Word Processing", "Machine Learning / AI", "File Compression", "Disk Formatting"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Artificial Intelligence (AI) & Data Analytics",
                "Short",
                "Define Artificial Intelligence (AI) and name two real-world AI applications.",
                """1. Definition: Artificial Intelligence (AI) is a branch of Computer Science focused on building systems capable of performing tasks that typically require human intelligence.
2. Core Capabilities: Encompasses learning from experience, natural language understanding, computer vision, and automated decision-making.
3. How It Differs from Normal Code: Traditional software follows fixed hardcoded rules; AI models learn patterns dynamically from training datasets.
4. Application 1 — Voice & Text Assistants: Siri, Google Assistant, and translation tools converting speech accurately across languages.
5. Application 2 — Healthcare & Banking Security: Medical scan tumor detection and real-time credit-card fraud blocking.""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Artificial Intelligence (AI) & Data Analytics",
                "Short",
                "Write a Python program that computes the pass percentage and highest score from a list of student marks.",
                """# 1. Sample marks dataset for six Class XI students
marks = [78, 45, 92, 33, 66, 84]
# 2. Filter passing scores (>= 40)
passed = [m for m in marks if m >= 40]
# 3. Calculate overall pass percentage and class maximum
pass_pct = (len(passed) / len(marks)) * 100
top_score = max(marks)
# 4. Display analytics summary (Pass %: 83.3% | Top Score: 92)
print(f"Pass Rate: {pass_pct:.1f}% | Highest Marks: {top_score}")""",
                cat="Coding",
                marks=3,
                source_ref="Book Topic Coding Practice",
            ),
            _q("Information Reliability & Assistive Technologies", "Short", "List five examples of Assistive Technologies and describe who each helps.", """1. Screen Readers (e.g., NVDA, JAWS): Convert digital on-screen text into spoken audio for visually impaired students.
2. Refreshable Braille Displays: Translate screen characters into raised tactile Braille dots for blind readers.
3. Digital Hearing Aids & Closed Captioning: Amplify sound frequencies and show live subtitles for hearing-impaired users.
4. Speech-to-Text Software: Allows learners with hand mobility impairments to dictate essays and code using voice.
5. Adaptive Keyboards & Eye-Tracking Mice: Enable users with severe physical disabilities to operate computers independently.""", cat="Theory", marks=3, source_ref="BIEK 2027 Caliber (Book Topic)"),
        ],
    },
    # =========================================================================
    # CHAPTER 6: DIGITAL LITERACY
    # =========================================================================
    {
        "match_keywords": ("digital literacy",),
        "topics": [
            "Digital Literacy & Advanced Web Search",
            "Research Data Types & Collection Strategies",
            "Research Ethics, Plagiarism & Communicating Findings",
        ],
        "exercises": [
            # Ch 6 MCQs
            _q("Digital Literacy & Advanced Web Search", "MCQ", "Which of the following best describes digital literacy?", "(b) The ability to use digital tools to find, evaluate, create, and communicate information responsibly", ["The ability to type quickly using a keyboard", "The ability to use digital tools to find, evaluate, create, and communicate information responsibly", "The ability to install software on a computer", "The ability to use social media for entertainment"]),
            _q("Research Data Types & Collection Strategies", "MCQ", "A student asks classmates, 'How does mobile phone use affect your concentration during study?' What type of data is mainly collected?", "(c) Qualitative data because it collects opinions and experiences", ["Quantitative data because it can be counted easily", "Secondary data because classmates already know the answer", "Qualitative data because it collects opinions and experiences", "Numerical data because mobile phone use is related to time"]),
            _q("Digital Literacy & Advanced Web Search", "MCQ", "Which search query is most suitable for finding a reliable PDF report about internet usage in Pakistan?", "(c) \"internet usage in Pakistan\" filetype:pdf", ["internet usage Pakistan", "best internet use in Pakistan social media", "\"internet usage in Pakistan\" filetype:pdf", "Pakistan internet all websites latest"]),
            _q("Research Data Types & Collection Strategies", "MCQ", "Which option is the best example of primary data?", "(c) Survey responses collected directly from Class XI students", ["A government report downloaded from the internet", "A research article written by another author", "Survey responses collected directly from Class XI students", "Statistics copied from an online database"]),
            _q("Research Ethics, Plagiarism & Communicating Findings", "MCQ", "Why are spreadsheets useful when presenting research data?", "(b) They help organize data, perform calculations, and create charts", ["They automatically make the research question correct", "They help organize data, perform calculations, and create charts", "They replace the need for collecting original data", "They ensure all online information is reliable"]),
            _q("Research Ethics, Plagiarism & Communicating Findings", "MCQ", "A digital artefact created after research should mainly:", "(b) communicate results and conclusions clearly", ["repeat long paragraphs from websites", "communicate results and conclusions clearly", "include decoration only", "avoid any data visuals"]),
            _q("Research Data Types & Collection Strategies", "MCQ", "Data collected directly by the researcher is called:", "(c) Primary data", ["Secondary data", "Processed data", "Primary data", "Digital data"]),
            _q("Digital Literacy & Advanced Web Search", "MCQ", "Which search operator helps search within a specific website or domain?", "(d) site:", ["OR", "AND", "NOT", "site:"]),
            _q("Research Ethics, Plagiarism & Communicating Findings", "MCQ", "Copying someone else's work without giving credit is called:", "(d) Plagiarism", ["Copyright", "Referencing", "Citation", "Plagiarism"]),
            _q("Research Ethics, Plagiarism & Communicating Findings", "MCQ", "Asking permission before collecting responses is part of research:", "(d) Ethics", ["Analysis", "Sampling", "Presentation", "Ethics"]),
            # Ch 6 Fill in the Blanks (5 lines)
            _q(
                "Research Ethics, Plagiarism & Communicating Findings",
                "Short",
                "Fill in the Blanks (Unit 6): (i) A well-defined ____ helps a student choose suitable data-collection methods and stay focused during research. (ii) Data collected directly by the researcher through surveys, interviews or observation is called ____ data. (iii) Data taken from reports, books, websites or databases prepared by others is called ____ data. (iv) Copying words, images or ideas without giving credit is called ____. (v) Asking permission before collecting responses is part of research ____.",
                """1. (i) research question — clear guiding question defining study scope.
2. (ii) Primary — original firsthand data gathered directly by the researcher.
3. (iii) Secondary — pre-existing published data collected earlier by others.
4. (iv) Plagiarism — unethical copying of words/ideas without proper attribution.
5. (v) ethics — obtaining informed consent and protecting respondent privacy.""",
            ),
            # Ch 6 Short Questions (5+ lines)
            _q(
                "Digital Literacy & Advanced Web Search",
                "Short",
                "Define digital literacy in your own words.",
                """1. Core Definition: Digital literacy is the set of skills required to discover, critically evaluate, organize, create, and share information safely using digital technology.
2. Effective Searching: Includes using precision search operators (`"phrase"`, `site:`, `filetype:`) to locate authoritative facts fast.
3. Source Evaluation: Checking author authority, publication date, evidence, and bias before trusting websites.
4. Ethical Creation: Writing original work, citing references properly, respecting copyright, and avoiding plagiarism.
5. Online Safety: Protecting personal privacy, passwords, and respectful digital citizenship across platforms.""",
            ),
            _q(
                "Research Data Types & Collection Strategies",
                "Short",
                "Differentiate between qualitative and quantitative data.",
                """| Feature | Qualitative Data | Quantitative Data |
|---|---|---|
| Nature of Data | Descriptive words, opinions, colors, reasons | Numerical counts, percentages, marks, duration |
| Guiding Question | Answers "Why?" or "How did users experience it?" | Answers "How many?", "How much?", or "What score?" |
| Collection Methods | Open-ended interviews, observations, notes | Structured MCQs, sensors, lab tests, polls |
| Analysis Method | Grouping themes and narrative coding | Averages, percentages, bar/line charts, statistics |
| Real Example | "Students find nested loops confusing" | "68% of students scored >= 75 marks" |""",
            ),
            _q(
                "Research Data Types & Collection Strategies",
                "Short",
                "Define primary data and secondary data with one example of each.",
                """| Dimension | Primary Data | Secondary Data |
|---|---|---|
| Definition | Original firsthand data collected directly by researcher | Pre-existing data already gathered and published earlier |
| Freshness & Control | Up-to-date and tailored to exact research needs | Previously compiled; saves time and field cost |
| Collection Tools | Student surveys, live interviews, sensors, observations | Govt PDFs, census books, published research articles |
| Accuracy Verification | Researcher controls quality directly at collection | Researcher must verify source credibility & date |
| Real-World Example | Running a 50-student class poll on Python practice | Downloading Sindh literacy figures from gov.pk report |""",
            ),
            _q(
                "Research Data Types & Collection Strategies",
                "Short",
                "Write any four steps of designing a data-collection approach.",
                """1. Step 1 — Define Clear Research Question: Narrow down exactly what needs investigating so survey questions stay focused.
2. Step 2 — Choose Strategy & Data Type: Decide between primary surveys/interviews or secondary reports (qualitative vs quantitative).
3. Step 3 — Select Sample & Ensure Ethics: Determine a fair representative group and obtain informed consent while keeping identities private.
4. Step 4 — Draft Unbiased Questions & Pilot Test: Test questions on 3–5 peers to fix confusing wording before wide rollout.
5. Step 5 — Collect, Clean & Organize: Gather responses carefully, remove invalid/duplicate records, and enter into a spreadsheet.""",
            ),
            _q(
                "Research Ethics, Plagiarism & Communicating Findings",
                "Short",
                "Name any three digital tools used to present data.",
                """1. Spreadsheets (MS Excel / Google Sheets): Clean raw figures, compute averages/percentages with formulas, and generate bar, line, and pie charts.
2. Presentation Software (MS PowerPoint / Google Slides): Combine headline takeaways, charts, and speaker notes cleanly for live class briefings.
3. Infographic Design Tools (Canva / Piktochart): Compress complex survey conclusions into eye-catching one-page visual posters.
4. Word Processors / PDF Reports (MS Word / Google Docs): Present complete methodology, reference citations, and full data tables formally.
5. Choice Guideline: Pick the tool matching the audience — visual slides for talks, formal reports for teachers/boards.""",
            ),
            # Ch 6 Detailed Questions (6-7 headings, 15-20+ lines)
            _q(
                "Digital Literacy & Advanced Web Search",
                "Long",
                "Explain the concept of digital literacy. Why is it necessary for students in modern education?",
                """### 1. Definition of Digital Literacy
Digital literacy is much more than basic typing or using social apps; it is the critical ability to locate, evaluate, organize, create, and communicate information responsibly and safely via digital platforms.

### 2. Pillar 1 — Advanced Information Search
- Students apply precision query operators (`site:biek.edu.pk`, `filetype:pdf`, `"exact phrase"`, `-exclude`) to bypass noise.
- Targeted queries locate authentic primary reports, textbooks, and board syllabi in seconds instead of guessing keywords.

### 3. Pillar 2 — Critical Source Evaluation
- Equips learners to verify `.edu`/`.gov` authority, named authors, publication dates, and supporting citations.
- Prevents students from quoting unverified viral rumors or AI hallucinations inside assignments.

### 4. Pillar 3 — Ethical Citation & Academic Integrity
- Teaches proper quoting, genuine paraphrasing, copyright respect, and bibliographic attribution.
- Helps students completely avoid plagiarism in class projects and formal research papers.

### 5. Pillar 4 — Productive Creation & Communication
- Enables learners to build clean Python scripts, Excel analytics charts, presentations, and infographics to communicate evidence clearly.

### 6. Digital Safety & Cybersecurity Habits
Protects learners against phishing scams, weak password reuse, and unsafe personal data sharing online.

### 7. Why Essential in Modern Education
With university admissions, digital libraries, coding assessments, and modern careers centered online, digital literacy is indispensable for student success.""",
            ),
            _q(
                "Research Data Types & Collection Strategies",
                "Long",
                "Describe the difference between qualitative and quantitative data with suitable examples.",
                """### 1. Introduction to Research Data Types
Effective research collects evidence tailored to the question asked. Data falls broadly into two complementary categories: Qualitative (descriptive) and Quantitative (numeric).

### 2. Qualitative Data Explained
Qualitative data captures non-numerical qualities, opinions, attitudes, behaviors, and lived experiences recorded as words, transcripts, or observations.

### 3. Quantitative Data Explained
Quantitative data measures quantities expressible numerically (counts, percentages, marks, duration, prices) amenable to statistical formulas.

### 4. Structured Comparison Table
| Dimension | Qualitative Data | Quantitative Data |
|---|---|---|
| Format | Words, quotes, descriptions | Numbers, counts, measurements |
| Goal | Understand "Why" & "How" | Measure "How many" & "How much" |
| Tools | Interviews, focus observations | Polls, quizzes, sensors |
| Analysis | Theme coding & narratives | Mean, %, charts, Excel tables |

### 5. Concrete Educational Examples
- Qualitative Example: Recording student responses to *"Why do you struggle with Python loops?"* (e.g., *"Tracing nested indentation feels confusing"*).
- Quantitative Example: Measuring *"How many out of 60 students solved Question 4 correctly?"* (48/60 = 80%, average time = 6.4 min).

### 6. Mixed-Methods Synergy
Combining both approaches works best: quantitative numbers highlight WHAT happened, while qualitative interviews explain WHY it happened.""",
            ),
            _q(
                "Research Data Types & Collection Strategies",
                "Long",
                "Explain any four data-collection strategies: interviews, surveys, prototypes, observations, and simulations.",
                """### 1. Introduction to Data Collection Strategies
Selecting the right data-collection method ensures evidence accurately answers the research question while staying realistic within time and cost limits.

### 2. Strategy 1 — Surveys (Questionnaires)
- Collect standardized answers (MCQs, Likert ratings, short text) quickly from large groups via Google Forms or paper.
- Yield clean quantitative datasets ready for spreadsheets, averages, and charts.

### 3. Strategy 2 — Interviews
- Conduct structured or semi-structured one-on-one conversations with teachers, students, or domain experts.
- Uncover deep qualitative motivations and follow-up clarifications that fixed questionnaires miss.

### 4. Strategy 3 — Observations
- Watch participants perform real tasks in their natural environment (e.g., observing students in the computer lab).
- Capture authentic workflow difficulties without relying solely on faulty self-reported memories.

### 5. Strategy 4 — Prototypes
- Build an early interactive UI mockup or clickable wireframe to gather early usability feedback.
- Spot navigation flaws cheaply before writing the final software code.

### 6. Strategy 5 — Simulations
- Execute computer models mimicking real-world physics, networks, or IoT sensors under "what-if" tests.
- Evaluate dangerous or expensive edge scenarios safely in software first.

### 7. Comparison Diagram (3D)
[Diagram:collection_strategies]""",
            ),
            _q(
                "Research Data Types & Collection Strategies",
                "Long",
                "Describe the steps involved in designing a data-collection approach for a research question.",
                """### 1. Purpose of Structured Design
Poorly planned surveys gather vague, biased, or unusable data. Following systematic design steps produces trustworthy, ethical research evidence.

### 2. Step 1 — Define a Specific Research Question
- Frame one crisp, measurable question (e.g., *"How does daily Python practice affect Class XI exam marks?"*).
- Avoid broad vague prompts so every question stays relevant.

### 3. Step 2 — Choose Data Sources & Collection Methods
- Decide between firsthand primary surveys/interviews or published secondary govt/academic datasets.
- Balance quantitative counts/scores with qualitative student explanations.

### 4. Step 3 — Define Target Population & Fair Sampling
- Select an unbiased, representative sample across sections rather than asking only close friends.
- Choose a practical sample size yielding meaningful patterns.

### 5. Step 4 — Write Clear Questions & Protect Ethics
- Avoid leading or double-barreled wording; inform participants honestly about study goals and get consent.
- Protect student privacy by omitting sensitive personal IDs from reports.

### 6. Step 5 — Pilot Test & Refine
Run a small trial on 5 classmates to fix confusing options or broken skips before official release.

### 7. Design Flowchart Diagram (3D)
[Diagram:research_cycle]""",
            ),
            _q(
                "Research Ethics, Plagiarism & Communicating Findings",
                "Long",
                "Explain how spreadsheets, presentations, infographics, and reports can be used to communicate research findings.",
                """### 1. Importance of Communicating Findings
Collecting valid data achieves nothing unless insights are transformed into clear, persuasive formats tailored to the target audience (principals, peers, or examiners).

### 2. Tool 1 — Spreadsheets (MS Excel / Google Sheets)
- Clean raw responses, remove outliers, and run `SUM`, `AVERAGE`, and `COUNTIF` formulas automatically.
- Generate Bar, Line, and Pie charts backed directly by live data tables.

### 3. Tool 2 — Presentations (PowerPoint / Google Slides)
- Built for live briefings to classes, management, or parents.
- Keep each slide focused on one clear headline takeaway, large chart, and concise talking points.

### 4. Tool 3 — Infographics
- Combine bold headline percentages, crisp icons, and mini comparison visuals onto a single poster.
- Communicate key findings at a glance for bulletin boards and digital awareness campaigns.

### 5. Tool 4 — Written Reports & PDFs
- Provide complete academic rigor: title page, research question, methodology, limitations, findings, and bibliography.
- Allow formal examination grading, reproducible verification, and proper source citation.

### 6. Tool Selection Guide Diagram (3D)
[Diagram:comms_tools]

### 7. Golden Rule Across All Formats
Always label chart axes/units accurately and cite every secondary source transparently.""",
            ),
        ],
        "extra_practice": [
            _q("Digital Literacy & Advanced Web Search", "MCQ", "Which search operator forces Google/Bing to match an exact phrase?", "(a) Quotation marks (\"...\")", ["Quotation marks (\"...\")", "site:", "filetype:", "OR"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q("Digital Literacy & Advanced Web Search", "MCQ", "Which search operator restricts results strictly to a specific file extension such as PDF or DOCX?", "(b) filetype:", ["site:", "filetype:", "intitle:", "exact:"], source_ref="BIEK 2027 Caliber (Book Topic)"),
            _q(
                "Digital Literacy & Advanced Web Search",
                "Short",
                "Explain the use of `site:` and `filetype:` search operators with one example each.",
                """1. Purpose of Search Operators: Advanced commands narrow massive web results down to trusted portals and exact document types.
2. `site:` Operator Meaning: Restricts search engine hits strictly to pages hosted under one specific domain or institution website.
3. `site:` Example: `site:biek.edu.pk model paper 2027` searches ONLY official BIEK Karachi web pages.
4. `filetype:` Operator Meaning: Filters hits strictly to downloadable documents matching a given file extension (`pdf`, `docx`, `xlsx`).
5. `filetype:` Example: `"computer systems" filetype:pdf` returns only PDF textbooks and official notes.""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Digital Literacy & Advanced Web Search",
                "Short",
                "Explain the role of Quotation Marks (\"...\") and Minus (-) operators in web searching with examples.",
                """1. Exact Phrase Matching (`"..."`): Placing words inside double quotes forces the search engine to match those exact words in that exact order.
2. Quotation Example: `"Software Development Life Cycle phases"` skips unrelated pages mentioning those words separately.
3. Exclusion Operator (`-`): Prefixing a word with a minus sign hides any web page containing that unwanted term.
4. Exclusion Example: `python operators -snake` excludes biology articles about python snakes!
5. Combined Power Query: `site:edu.pk "digital literacy" -advertisement filetype:pdf` yields pure academic PDFs immediately.""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Digital Literacy & Advanced Web Search",
                "Long",
                "Explain five essential web search operators (`\"...\"`, `site:`, `filetype:`, `-`, `OR`) and write an evaluation checklist to verify website credibility.",
                """### 1. Why Structured Web Search Matters
Typing vague words returns millions of ads and blogs. Mastering targeted Boolean and search operators locates official academic literature in seconds.

### 2. Operator 1 & 2 — Exact Phrase (`"..."`) & Domain (`site:`)
- `"..."`: Matches exact word order (e.g., `"binary search algorithm"`).
- `site:`: Limits results to a chosen domain or institutional suffix (e.g., `site:.gov.pk` or `site:biek.edu.pk`).

### 3. Operator 3, 4 & 5 — `filetype:`, Minus (`-`), and `OR`
- `filetype:pdf`: Targets downloadable research PDFs or spreadsheets (`filetype:xlsx`).
- `-term`: Filters out irrelevant words (e.g., `apple -fruit`).
- `OR`: Matches either keyword synonym (e.g., `SDLC OR "software life cycle"`).

### 4. Search Filtering Diagram (3D)
[Diagram:search_funnel]

### 5. Website Credibility Checklist
1) Domain Extension: Prefer `.edu`, `.gov`, or established academic publishers.
2) Authorship: Named qualified author or institution with clear contact info.
3) Evidence & Citations: Claims backed by primary references rather than opinions.
4) Freshness: Updated publication date matching the current syllabus.

### 6. Summary
Combining smart query filters with critical source checks turns any student into a fast, accurate digital researcher.""",
                cat="Theory",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Research Ethics, Plagiarism & Communicating Findings",
                "Short",
                "What is the difference between Citation and Copyright?",
                """| Aspect | Citation | Copyright |
|---|---|---|
| Core Definition | Academic acknowledgment crediting author, book, or URL | Legal intellectual property right controlling copying/sale |
| Main Purpose | Prevents plagiarism and lets readers verify primary facts | Protects creators legally and financially against piracy |
| Applicability | Always required for quotes, paraphrases, and public stats | Automatically protects creative books, code, images, videos |
| Overlap Rule | Even free/open Creative Commons work STILL requires Citation | Copying copyrighted books commercially violates law even if cited |
| Practical Example | Adding `(Sindh Textbook Board, 2026)` below a summary | Scanning & selling an entire textbook without publisher permission |""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Research Ethics, Plagiarism & Communicating Findings",
                "Short",
                "List five key ethical rules a student must follow when conducting research surveys.",
                """1. Informed Consent: Clearly tell classmates or respondents what the survey studies before they answer.
2. Voluntary Participation: Never pressure or force anyone to complete questions; allow skipping sensitive items freely.
3. Privacy & Anonymity: Avoid collecting real names, phone numbers, or CNICs when anonymous statistics suffice.
4. Honesty in Reporting: Never fabricate, alter, or delete valid responses just to make graphs look nicer.
5. Proper Attribution: Cite every external article, image, or statistic instead of copying without credit (zero plagiarism).""",
                cat="Theory",
                marks=3,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Research Ethics, Plagiarism & Communicating Findings",
                "Long",
                "What is Plagiarism and why is it harmful? Explain four practical ways students can avoid plagiarism and follow research ethics.",
                """### 1. Definition of Plagiarism
Plagiarism is presenting someone else's exact words, program code, diagrams, photos, or research ideas as your own original work without acknowledging the true source.

### 2. Forms & Serious Consequences
- Direct copy-pasting from blogs/websites without quotation marks or citations.
- Patchwriting (tweaking only a few synonyms while stealing sentence structure) or reusing charts uncredited.
- Academic penalties include zero marks, project rejection, exam disqualification, and loss of credibility.

### 3. Method 1 — Quote Exact Words with Attribution
Whenever reproducing an author's exact sentence, wrap it cleanly inside `"quotation marks"` and state author name, publication year, or URL immediately.

### 4. Method 2 — Genuine Paraphrasing
- Study the original passage thoroughly, close the browser tab, and explain the core concept in your own words.
- Even after paraphrasing, STILL include an in-text citation attributing the original source.

### 5. Method 3 — Organized Reference Tracking
Save full URLs, book titles, authors, and access dates in a research log while reading so references are never lost at submission time.

### 6. Method 4 — Originality Checks & Informed Survey Consent
- Proofread drafts carefully or run originality checks before final submission.
- When gathering survey data, inform classmates transparently, obtain consent, and keep personal identities anonymous.

### 7. Summary Workflow
Ethical scholarship blends independent reasoning, honest reporting, participant privacy, and transparent citations.""",
                cat="Theory",
                marks=10,
                source_ref="BIEK 2027 Caliber (Book Topic)",
            ),
            _q(
                "Research Data Types & Collection Strategies",
                "Short",
                "Write a Python program to clean a list of survey ages by removing invalid entries (< 10 or > 25) and print the average age.",
                """# 1. Raw survey responses containing invalid outliers (-2, 99)
ages = [16, 17, -2, 18, 99, 17, 16]
# 2. Data Cleaning: filter only realistic student ages (10..25)
clean_ages = [a for a in ages if 10 <= a <= 25]
# 3. Calculate average age safely from cleaned list
avg_age = sum(clean_ages) / len(clean_ages) if clean_ages else 0
# 4. Print results -> Cleaned: [16, 17, 18, 17, 16] | Avg: 16.8
print("Cleaned Ages:", clean_ages, "| Average Age:", round(avg_age, 1))""",
                cat="Coding",
                marks=3,
                source_ref="Book Topic Coding Practice",
            ),
            _q(
                "Research Data Types & Collection Strategies",
                "Long",
                "Write a Python program that counts positive, neutral, and negative survey responses from a list and prints a percentage summary.",
                """### 1. Problem Overview
Survey responses often arrive as categorical text tags (`'pos'`, `'neu'`, `'neg'`). This program cleans whitespace/case, counts each category, and computes percentages suitable for charts or reports.

### 2. Data Summarization Logic Diagram (3D)
[Diagram:survey_stats]

### 3. Complete Python Program
  responses = ["pos", "neg", "POS", "neu", "pos", "neg", "neu", "pos"]
  cleaned = [r.strip().lower() for r in responses]
  total = len(cleaned)

  print(f"Total Valid Responses: {total}")
  print("-" * 34)
  for label, title in (("pos", "Positive"), ("neu", "Neutral"), ("neg", "Negative")):
      cnt = cleaned.count(label)
      pct = (cnt / total * 100) if total > 0 else 0
      print(f"{title:<10} : {cnt:>2} ({pct:5.1f}%)")

### 4. Step-by-Step Code Features
- `.strip().lower()` normalizes messy casing (`"POS"` counts cleanly as `"pos"`).
- `cleaned.count(label)` counts exact occurrences per option without external libraries.

### 5. Sample Output
  Total Valid Responses: 8
  ----------------------------------
  Positive   :  4 ( 50.0%)
  Neutral    :  2 ( 25.0%)
  Negative   :  2 ( 25.0%)

### 6. Extension Ideas
Pass percentages directly into a Bar or Pie chart in Matplotlib or export CSV summaries for Excel.""",
                cat="Coding",
                marks=10,
                source_ref="Book Topic Coding Practice",
            ),
        ],
    },
]


# =============================================================================
# Model Paper 2027 Answer Enrichment (for PDF extraction & Model Paper Questions)
# =============================================================================
MODEL_PAPER_ANSWERS: List[Tuple[str, str, str]] = [
    (
        "discrete and continuous quantity",
        "Short",
        """| Feature | Discrete Quantity | Continuous Quantity |
|---|---|---|
| Value Nature | Separate, countable values with gaps | Smooth unbroken values over a range |
| Signal Levels | Finite fixed states (0 / 1 binary steps) | Infinitely many fractional intermediate points |
| Resolution | Changes in discrete increments (e.g., 1, 2, 3) | Varies fluidly at every instant in time |
| Real Examples | Students in a room (42), digital switches | Air temperature (28.45 °C), sound wave |
| Noise Handling | High noise immunity via 0/1 thresholds | Sensitive to noise & waveform distortion |

[Diagram:signal_waves]""",
    ),
    (
        "nand gate diagram",
        "Short",
        """1. Definition: A NAND (NOT-AND) gate is a universal logic gate whose output is the exact complement of an AND gate.
2. Boolean Expression: Y = (A · B)' (output is 0 ONLY when both inputs A = 1 and B = 1).
3. Why Universal: Any other gate (AND, OR, NOT) can be built from NAND gates alone.
4. 3D Logic Gate Diagram:
[Diagram:nand_gate]
5. Truth Table:
| A | B | A · B | Y = (A · B)' |
|---|---|---|---|
| 0 | 0 | 0 | 1 |
| 0 | 1 | 0 | 1 |
| 1 | 0 | 0 | 1 |
| 1 | 1 | 1 | 0 |""",
    ),
    (
        "draw logic circuit of y",
        "Short",
        """1. Parse Boolean Expression: Y = A · B + C requires multiplying A and B first (AND gate), then adding C (OR gate).
2. Gate Count: Uses two basic logic gates — one 2-input AND gate and one 2-input OR gate.
3. Step 1 (Product): Feed signals A and B into the AND gate to generate intermediate output `A · B`.
4. Step 2 (Sum): Connect `(A · B)` and signal `C` into the OR gate to yield final output `Y`.
5. 3D Logic Circuit Diagram:
[Diagram:circuit_ab_plus_c]""",
    ),
    (
        "simplify 3 var k map",
        "Short",
        """1. Setup 3-Var Map: Draw 2 rows (A = 0, 1) and 4 Gray-coded columns (BC = 00, 01, 11, 10) for 8 cells.
2. Populate Minterms Σ(1, 3, 6, 7): Put 1 in m1 (001), m3 (011), m6 (110), and m7 (111); put 0 elsewhere.
3. Group Adjacent Ones: Pair (m1, m3) horizontally in row A=0, and pair (m6, m7) horizontally in row A=1.
4. Simplify Each Group: (m1, m3) keeps A'=1, C=1 (B varies 0->1 -> drops) = A'·C; (m6, m7) keeps A=1, B=1 (C drops) = A·B.
5. 3D K-Map Diagram (Final Answer: F = A'·C + A·B):
[Diagram:kmap_1367]""",
    ),
    (
        "why we use digital system",
        "Short",
        """1. High Noise Immunity: Because digital systems recognize only two states (0 and 1), minor signal interference can be cleaned completely without losing data.
2. Exact Accuracy & Lossless Copying: Digital documents, audio, and photos copy identically across generations unlike degrading analog tapes.
3. Easy Storage & Compression: Binary data packs densely into SSDs, cloud servers, and memory chips using compression algorithms.
4. Programmability & Flexibility: Digital hardware (CPUs) updates features instantly through software changes without rewiring physical circuits.
5. Security & Error Detection: Digital encryption, passwords, parity bits, and checksums protect data integrity cleanly.""",
    ),
    (
        "algorithm write two types of algorithm correctness",
        "Short",
        """1. Algorithm Definition: An algorithm is a finite, unambiguous, step-by-step logical procedure to transform valid inputs into the expected solution.
2. Core Characteristic: Must be clear, finite, feasible, and independent of any specific programming language.
3. Type 1 — Partial Correctness: Guarantees that IF the algorithm terminates, its output satisfies the exact problem specification.
4. Type 2 — Total Correctness: Combines Partial Correctness WITH a formal guarantee that the algorithm ALWAYS terminates (never loops infinitely).
5. Verification Tip: Both are checked using boundary test cases and step-by-step trace tables.""",
    ),
    (
        "how many types of error occurred in python",
        "Short",
        """1. Three Error Categories: Python programming errors fall into (1) Syntax Errors, (2) Runtime Errors, and (3) Logical Errors.
2. Syntax Error: Violates Python language grammar (e.g., forgetting `:` after `if x > 0`), preventing the script from starting.
3. Runtime Error: Valid syntax that fails mid-execution (e.g., `ZeroDivisionError` when computing `10 / 0`, or invalid `int('abc')`).
4. Logical Error: Code completes cleanly with zero crashes, yet outputs wrong results (e.g., forgetting parentheses in `avg = a + b / 2`).
5. Debugging Rule: Fix Syntax first, guard Runtime crashes with checks/`try-except`, and catch Logical errors with test values.""",
    ),
    (
        "what do you mean by decomposition",
        "Short",
        """1. Definition: Decomposition is the Computational Thinking technique of breaking a large, complex problem into smaller, manageable sub-problems.
2. Sub-Problem Independence: Each smaller piece can be understood, designed, implemented, and tested separately.
3. Teamwork Advantage: Different developers work smoothly on separate modules (e.g., UI, Database, Scraper) in parallel.
4. Real-World Example: Building a College App splits into Student Admissions, Attendance Tracking, Fee Collection, and Exam Reports.
5. Reusability: Cleanly decomposed functions can later be reused across future software projects.""",
    ),
    (
        "define artificial intelligence",
        "Short",
        """1. Definition: Artificial Intelligence (AI) is the field of Computer Science dedicated to creating machines and software that mimic human intelligence.
2. Key Abilities: Enables computers to learn from data, recognize speech/images, reason logically, and adapt decisions.
3. Machine Learning Subset: Modern AI trains statistical models on sample datasets rather than relying solely on rigid hand-written rules.
4. Everyday Examples: Smartphone Face ID unlock, voice assistants, spam email filters, and medical diagnosis scans.
5. Importance: Automates repetitive analysis across healthcare, agriculture, finance, and assistive accessibility tools.""",
    ),
    (
        "difference between sensor and actuator",
        "Short",
        """| Feature | Sensor (Input) | Actuator (Output) |
|---|---|---|
| Primary Function | Detects and measures physical conditions | Executes physical motion, flow, or mechanical action |
| Signal Conversion | Physical quantity (heat, light) -> digital signal | Electrical control signal -> force, valve, or spin |
| Role in IoT Loop | Informs processor about live environment status | Applies processor decision onto environment |
| Controller Direction | Sends signals INWARD to controller | Receives commands OUTWARD from controller |
| Real Examples | Soil moisture probe, LM35 temp sensor, camera | Irrigation water valve, DC motor fan, smart lock |""",
    ),
    (
        "compare waterfall and agile",
        "Short",
        """| Feature | Waterfall Model | Agile Model |
|---|---|---|
| Workflow Style | Linear, sequential step-by-step phases | Iterative, incremental 1–4 week Sprints |
| Handling Change | Difficult and costly after design freeze | Welcomes changing requirements every Sprint |
| Delivery Pattern | One complete product released at the end | Working shippable increments after each Sprint |
| Client Feedback | Mainly at initial planning & final sign-off | Continuous feedback & demo after every Sprint |
| Best Use Case | Fixed-requirement safety or compliance projects | Fast-evolving web, mobile, and student apps |""",
    ),
    (
        "difference between for loop and a while loop",
        "Short",
        """| Feature | `for` Loop | `while` Loop |
|---|---|---|
| Iteration Type | Definite iteration over sequence / `range()` | Indefinite iteration while condition is `True` |
| Counter Control | Automatically managed by `range()` or sequence | Updated manually inside the loop body |
| Ideal Usage | Number of repetitions known in advance | Sentinel / user-driven condition loops |
| Infinite Loop Risk | Low (stops cleanly at sequence end) | Higher if loop variable is never updated |
| Python Example | `for i in range(5): print(i)` | `i = 0; while i < 5: i += 1` |""",
    ),
    (
        "explain any five logic gates",
        "Long",
        """### 1. Introduction to Logic Gates
Logic gates are electronic circuits that take one or more binary inputs (0/1) and output a binary result according to Boolean algebra, forming the hardware foundation of CPUs and memory.

### 2. AND Gate (Y = A · B)
Outputs `1` ONLY when ALL inputs are `1`; otherwise outputs `0`. Acts as logical multiplication.

### 3. OR Gate (Y = A + B)
Outputs `1` when AT LEAST ONE input is `1`; outputs `0` only when all inputs are `0`.

### 4. NOT Gate / Inverter (Y = A')
Single-input gate that outputs the exact complement of its input (`0 -> 1`, `1 -> 0`).

### 5. NAND Gate (Y = (A · B)') & NOR Gate (Y = (A + B)')
- NAND (Universal Gate): Inverse of AND; outputs `0` iff all inputs are `1`.
- NOR (Universal Gate): Inverse of OR; outputs `1` iff all inputs are `0`.

### 6. 3D Logic Diagrams of Five Gates
[Diagram:five_gates]

### 7. Truth Table Summary
| A | B | AND | OR | NAND | NOR | NOT(A) |
|---|---|---|---|---|---|---|
| 0 | 0 | 0 | 0 | 1 | 1 | 1 |
| 0 | 1 | 0 | 1 | 1 | 0 | 1 |
| 1 | 0 | 0 | 1 | 1 | 0 | 0 |
| 1 | 1 | 1 | 1 | 0 | 0 | 0 |""",
    ),
    (
        "software development life cycle sdlc with diagram",
        "Long",
        """### 1. Introduction to SDLC
The Software Development Life Cycle (SDLC) is a structured engineering methodology guiding teams through software planning, analysis, design, coding, testing, deployment, and maintenance.

### 2. Phase 1 & 2 — Planning & Requirement Analysis
- Planning: Studies technical, economic, and operational feasibility. Deliverable: Feasibility Study.
- Requirement Analysis: Gathers stakeholder expectations into a formal **SRS (Software Requirements Specification)**.

### 3. Phase 3 — System Design
Converts SRS specifications into database ER diagrams, user interfaces, network topology, and program flowcharts (SDD Document).

### 4. Phase 4 — Coding / Implementation
Programmers write clean modular source code in languages such as Python, Java, or SQL following design specs.

### 5. Phase 5 — Testing
QA teams verify software quality through Unit Testing, Integration, White-Box, Black-Box, and Acceptance tests to fix bugs before launch.

### 6. Phase 6 & 7 — Deployment & Maintenance
Software goes live for end users, followed by ongoing Corrective (bug fix), Adaptive (new OS), Perfective (new features), and Preventive maintenance.

### 7. 3D SDLC Cycle Diagram
[Diagram:sdlc]""",
    ),
    (
        "explain python data types int float str bool",
        "Long",
        """### 1. Introduction to Python Data Types
Data types classify the kind of value stored inside a variable so Python allocates appropriate memory and knows which operations (addition, slicing, logic checks) are permitted.

### 2. Integer (`int`)
Represents positive or negative whole numbers with no decimal point and arbitrary precision.
Example: `students = 45`, `year = 2027`, `temp = -5`.

### 3. Floating-Point (`float`)
Represents real numbers containing decimal fractions or scientific notation.
Example: `pi = 3.14159`, `gpa = 3.85`. Note that `/` division always yields `float`.

### 4. String (`str`)
Ordered, immutable sequence of Unicode characters wrapped in single, double, or triple quotes. Supports concatenation (`+`), length `len()`, and indexing.
Example: `board = "BIEK Karachi"`.

### 5. Boolean (`bool`)
Represents binary truth values (`True` or `False`), produced by comparisons (`10 > 5`) and controlling `if`/`while` decisions.

### 6. Comparison & Type Conversion Table
| Type | Keyword | Mutable? | Example | Type Cast |
|---|---|---|---|---|
| Int | `int` | No | `x = 100` | `int("100") -> 100` |
| Float | `float` | No | `y = 12.5` | `float("12.5") -> 12.5` |
| Str | `str` | No | `s = "Python"` | `str(2027) -> "2027"` |
| Bool | `bool` | No | `ok = True` | `bool(1) -> True` |

### 7. Verification Demo Code
  a, b, s, flag = 20, 4.5, "CS", True
  print(type(a), type(b), type(s), type(flag))""",
    ),
    (
        "describe any two searching algorithm",
        "Long",
        """### 1. Overview of Searching Algorithms
Searching algorithms locate whether a target item (KEY) exists inside a collection of elements and return its position index (or -1 if absent).

### 2. Algorithm 1 — Linear Search
Inspects each list index sequentially (`0, 1, 2, ...`) until the target value matches or the list ends. Works on **both sorted and unsorted** lists (`O(n)` worst-case).

### 3. Algorithm 2 — Binary Search
Operates strictly on **sorted** lists. Compares KEY with middle index `MID = (BEG + END) // 2`, discarding half the array on every step (`O(log2 n)`).

### 4. 3D Trace Diagram (Linear vs Binary)
[Diagram:searching_trace]

### 5. Which Algorithm is Best for Large Datasets?
**Binary Search** is overwhelmingly best for large datasets because eliminating 50% of search items per step keeps query time near-instantaneous regardless of scale.

### 6. Complexity Comparison Table
| Criterion | Linear Search | Binary Search |
|---|---|---|
| Order Required | Any (Unsorted OK) | Must be Sorted |
| Worst Case | `N` comparisons | `log2(N)` comparisons |
| 10,000 Elements | 10,000 checks | Only ~14 checks |
| Approach | Sequential scan | Divide and conquer (`MID`) |

### 7. Practical Python Summary
Use Binary Search whenever searching large sorted catalogs, phonebooks, or database indexes frequently.""",
    ),
    (
        "explain database relationship with examples",
        "Long",
        """### 1. Introduction to Database Relationships
In relational DBMS systems (like MS Access or SQLite), data is distributed across normalized tables linked cleanly through Primary Keys and Foreign Keys instead of cramming everything into one giant repetitive sheet.

### 2. Relationship 1 — One-to-One (1:1)
One record in Table A links to at most one record in Table B, and vice versa.
Example: One `Student` is issued one unique `RollNo_Slip` (or Citizen <-> CNIC).

### 3. Relationship 2 — One-to-Many (1:M)
One parent record in Table A connects to multiple child records in Table B, while each child row points to one parent. Implemented by adding parent's Primary Key as a Foreign Key inside Table B.
Example: One `College Department` has many `Students`.

### 4. Relationship 3 — Many-to-Many (M:N)
Multiple records in Table A associate with multiple records in Table B. Implemented by splitting M:N into two 1:M relationships via a **Junction Table**.
Example: Many `Students` enroll in many `Courses` via an `Enrollments(StudentID, CourseID)` table.

### 5. 3D Relational ER Diagrams
[Diagram:er_11_1m_mn]

### 6. Enforcing Integrity
Referential Integrity rules block inserting child records whose Foreign Key does not exist in the parent table.

### 7. Conclusion
Proper relationships eliminate duplicate records, enforce consistency, and unlock powerful multi-table SQL joins.""",
    ),
    (
        "different bitwise operators available in python",
        "Long",
        """### 1. Introduction to Bitwise Operators
Bitwise operators work directly on the binary (0s and 1s) bits of integer operands, offering ultra-fast bit masking, flag toggles, and hardware-level shifts.

### 2. Bitwise `&` (AND), `|` (OR), and `^` (XOR)
- `&` (AND): Result bit is `1` ONLY if both bits are `1` (`10 & 4 == 0`).
- `|` (OR): Result bit is `1` if either bit is `1` (`10 | 4 == 14`).
- `^` (XOR): Result bit is `1` when corresponding bits differ (`10 ^ 4 == 14`).

### 3. Bitwise `~` (NOT) & Shifts (`<<`, `>>`)
- `~` (NOT): Inverts all bits using two's complement (`~x == -(x + 1)`).
- `<<` (Left Shift): Shifts bits left by k positions (multiplies by 2^k).
- `>>` (Right Shift): Shifts bits right by k positions (floor-divides by 2^k).

### 4. Single-Bit Truth Table
| A | B | A & B | A OR B | A ^ B |
|---|---|---|---|---|
| 0 | 0 | 0 | 0 | 0 |
| 0 | 1 | 0 | 1 | 1 |
| 1 | 0 | 0 | 1 | 1 |
| 1 | 1 | 1 | 1 | 0 |

### 5. 3D Binary Calculation Diagram (a = 10 = 1010, b = 4 = 0100)
[Diagram:bitwise]

### 6. Complete Runnable Python Example
  a, b = 10, 4
  print("AND:", a & b, "OR:", a | b, "XOR:", a ^ b)
  print("NOT:", ~a, "LShift:", a << 1, "RShift:", a >> 1)

### 7. Practical Applications
Widely applied in subnet masks, encryption, pixel graphics, compression, and microcontroller registers.""",
    ),
]


def _lookup_model_paper_solution(qtext: str, qtype: str, options: List[str]) -> str:
    """
    Provide verified, structured solutions for known BIEK 2027 Model Paper questions
    or fallback structured templates matching Short (5+ lines) / Long (6+ headings) rules.
    """
    norm = normalize_question_text(qtext)
    for cue, target_type, ans in MODEL_PAPER_ANSWERS:
        if qtype == target_type and all(tok in norm for tok in cue.split() if len(tok) > 1):
            return ans

    # Match MCQ answers from curated banks if exact/near match exists
    for bank in CHAPTER_CURATED_BANKS:
        for item in bank["exercises"] + bank["extra_practice"]:
            item_norm = normalize_question_text(item["question_text"])
            if item["question_type"] == qtype and (item_norm == norm or (len(norm) > 18 and item_norm in norm)):
                return item["answer"]

    if qtype == "MCQ" and options:
        low = norm
        # Keyword hints for typical BIEK 2027 MCQ options
        mcq_cues = [
            (("digital signal",), "two value"),
            (("routing", "osi"), "network"),
            (("primary source",), "interview"),
            (("truth table", "input combination"), "truth table"),
            (("first phase", "sdlc"), "requirement"),
            (("inverter",), "not"),
            (("comments", "python"), "#"),
            (("arranging", "specific order"), "sorting"),
            (("indentation", "python"), "4 space"),
            (("retrieve data",), "query"),
            (("step by step", "logical procedure"), "algorithm"),
            (("binary search", "requires"), "sorted"),
            (("is a dbms",), "access"),
            (("copying work", "without giving credit"), "plagiarism"),
            (("converts", "text into speech"), "screen reader"),
        ]
        for keys, ans_sub in mcq_cues:
            if all(k in low for k in keys):
                for idx, opt in enumerate(options):
                    if ans_sub in opt.lower():
                        return f"({chr(65 + idx)}) {opt}"
    return ""


def _pq_hash(ch_num: int, topic: str, qtext: str) -> str:
    raw = f"{ch_num}|{topic.lower()}|{qtext.strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def populate_practice_questions_for_chapters(db: Database) -> int:
    """
    1. Populates genuine end-of-chapter Exercise Questions + Solutions for every loaded chapter
       (into both `questions` with source_type='book_exercise' AND `practice_questions`).
    2. Adds BIEK 2027 Model-Paper-caliber Theory & Coding practice questions per topic.
    3. Mirrors any parsed BIEK 2027 Model Paper questions into their matched chapter topics
       with enriched solutions.
    """
    chapters = db.get_chapters()
    if not chapters:
        return 0

    db.clean_legacy_practice_and_model_rows()

    added_practice = 0
    for ch in chapters:
        ch_num = int(ch["chapter_number"])
        if ch_num == 3:
            db.split_legacy_control_topics(ch_num)
        ch_blob = f"{ch['title'].lower()} {' '.join(ch.get('subtopics', [])).lower()}"

        matched_bank: Optional[Dict[str, Any]] = None
        for bank in CHAPTER_CURATED_BANKS:
            if any(kw in ch_blob for kw in bank["match_keywords"]):
                matched_bank = bank
                break
        if matched_bank is None and 1 <= ch_num <= len(CHAPTER_CURATED_BANKS):
            matched_bank = CHAPTER_CURATED_BANKS[ch_num - 1]

        if matched_bank:
            # Always keep canonical chapter topics & rich keywords synchronized for PDF matching
            all_words = " ".join(
                matched_bank["topics"]
                + [item["question_text"] for item in matched_bank["exercises"]]
                + [item["question_text"] for item in matched_bank["extra_practice"]]
            )
            tok_counts = Counter(tokenize(all_words))
            top_kw = [w for w, _ in tok_counts.most_common(40)]
            db.update_chapter_extracted_data(
                chapter_id=ch["id"],
                summary=ch.get("summary") or "",
                key_points=ch.get("key_points") or [],
                slos=ch.get("slos") or [],
                subtopics=matched_bank["topics"],
                keywords=top_kw,
                raw_text=ch.get("raw_text") or "",
                ocr_completed=bool(ch.get("ocr_completed")),
            )

            # Insert/Refresh real Textbook Exercises
            for item in matched_bank["exercises"]:
                qhash = compute_question_hash(item["question_type"], item["question_text"], item["options"])
                db.add_question_if_unique(
                    {
                        "chapter_id": ch["id"],
                        "question_type": item["question_type"],
                        "category": item["category"],
                        "topic_name": item["topic"],
                        "question_text": item["question_text"],
                        "options": item["options"],
                        "answer_text": item["answer"],
                        "source_type": "book_exercise",
                        "paper_name": f"Book Exercise (Unit {ch_num})",
                        "year": "2026",
                        "source_url": "",
                        "normalized_hash": qhash,
                        "update_answer_if_exists": True,
                    }
                )
                pq_h = _pq_hash(ch_num, item["topic"], item["question_text"])
                res = db.add_practice_question_if_unique(
                    {
                        "chapter_id": ch["id"],
                        "chapter_number": ch_num,
                        "topic_name": item["topic"],
                        "category": item["category"],
                        "question_type": item["question_type"],
                        "marks": item["marks"],
                        "question_text": item["question_text"],
                        "options": item["options"],
                        "answer_or_code": item["answer"],
                        "source_ref": "Textbook Exercise",
                        "normalized_hash": pq_h,
                        "update_answer_if_exists": True,
                    }
                )
                if res is not None:
                    added_practice += 1

            # Insert/Refresh Book-based Model-Paper-caliber Theory & Coding practice questions
            for item in matched_bank["extra_practice"]:
                qhash = compute_question_hash(item["question_type"], item["question_text"], item["options"])
                db.add_question_if_unique(
                    {
                        "chapter_id": ch["id"],
                        "question_type": item["question_type"],
                        "category": item["category"],
                        "topic_name": item["topic"],
                        "question_text": item["question_text"],
                        "options": item["options"],
                        "answer_text": item["answer"],
                        "source_type": "book_practice",
                        "paper_name": item["source_ref"],
                        "year": "2027",
                        "source_url": "",
                        "normalized_hash": qhash,
                        "update_answer_if_exists": True,
                    }
                )
                pq_h = _pq_hash(ch_num, item["topic"], item["question_text"])
                res = db.add_practice_question_if_unique(
                    {
                        "chapter_id": ch["id"],
                        "chapter_number": ch_num,
                        "topic_name": item["topic"],
                        "category": item["category"],
                        "question_type": item["question_type"],
                        "marks": item["marks"],
                        "question_text": item["question_text"],
                        "options": item["options"],
                        "answer_or_code": item["answer"],
                        "source_ref": item["source_ref"],
                        "normalized_hash": pq_h,
                        "update_answer_if_exists": True,
                    }
                )
                if res is not None:
                    added_practice += 1

        # Mirror parsed BIEK 2027 Model Paper questions into matched topic with rich solution
        ch_updated = db.get_chapter(ch["id"]) or ch
        topics_list = ch_updated.get("subtopics") or []
        ch_qs = db.get_questions(chapter_id=ch["id"], source_type="biek_paper")
        for q in ch_qs:
            best_topic = q.get("topic_name") or _pick_best_topic(q["question_text"], topics_list, ch_num)
            rich_ans = q.get("answer_text") or ""
            matched_ans = _lookup_model_paper_solution(
                q["question_text"], q["question_type"], q.get("options", [])
            )
            if matched_ans:
                rich_ans = matched_ans
            pq_h = _pq_hash(ch_num, best_topic, q["question_text"])
            res = db.add_practice_question_if_unique(
                {
                    "chapter_id": ch["id"],
                    "chapter_number": ch_num,
                    "topic_name": best_topic,
                    "category": q.get("category") or classify_theory_or_coding(q["question_text"]),
                    "question_type": q["question_type"],
                    "marks": 1 if q["question_type"] == "MCQ" else (3 if q["question_type"] == "Short" else 10),
                    "question_text": q["question_text"],
                    "options": q.get("options", []),
                    "answer_or_code": rich_ans,
                    "source_ref": "BIEK 2027 Model Paper",
                    "normalized_hash": pq_h,
                    "update_answer_if_exists": True,
                }
            )
            if res is not None:
                added_practice += 1

    db.clean_practice_concept_duplicates()
    return added_practice


def _pick_best_topic(qtext: str, topics: List[str], ch_num: int) -> str:
    """Assign a BIEK Model Paper question to the closest topic inside its chapter."""
    if not topics:
        return f"Unit {ch_num} Model Paper Practice"
    q_tokens = set(tokenize(qtext))
    best_t = topics[0]
    best_overlap = -1
    for t in topics:
        t_tokens = set(tokenize(t))
        overlap = len(q_tokens & t_tokens)
        if overlap > best_overlap:
            best_overlap = overlap
            best_t = t
    low = qtext.lower()
    for t in topics:
        tl = t.lower()
        if any(k in low for k in ("k-map", "k map", "logic circuit", "boolean", "five logic gates", "seven logic gates")) and "k-map" in tl:
            return t
        if any(k in low for k in ("digital signal", "digital system", "discrete and continuous", "nand gate", "inverter", "truth table")) and "analog" in tl:
            return t
        if any(k in low for k in ("sdlc", "agile", "waterfall")) and "sdlc" in tl:
            return t
        if any(k in low for k in ("osi", "tcp", "udp", "routing")) and "osi" in tl:
            return t
        if any(k in low for k in ("arranging a collection", "sorting", "bubble", "selection sort")) and "sort" in tl:
            return t
        if any(k in low for k in ("search", "binary search", "linear search")) and "search" in tl:
            return t
        if any(k in low for k in ("algorithm correctness", "step-by-step logical procedure", "what is algorithm")) and "algorithm" in tl:
            return t
        if any(k in low for k in ("decomposition", "abstraction", "pattern recognition")) and "computational thinking" in tl:
            return t
        if any(k in low for k in ("types of error", "debugging", "syntax error", "runtime error")) and "debugging" in tl:
            return t
        if any(k in low for k in ("for loop", "while loop")) and "loops" in tl:
            return t
        if any(k in low for k in ("greater number", "if-else", "if-elif", "selection statement")) and "selection" in tl:
            return t
        if any(k in low for k in ("multiplication table", "area of a triangle")) and "coding program" in tl:
            return t
        if any(k in low for k in ("bitwise", "operator")) and "operator" in tl:
            return t
        if any(k in low for k in ("data types", "indentation", "comments in python")) and "syntax, variables" in tl:
            return t
        if any(k in low for k in ("retrieve data", "form and a report", "database object")) and "database objects" in tl:
            return t
        if any(k in low for k in ("relationship", "er ")) and "relationship" in tl:
            return t
        if any(k in low for k in ("is a dbms", "referential integrity")) and "database concepts" in tl:
            return t
        if any(k in low for k in ("primary source", "assistive technology", "screen reader")) and "reliability" in tl:
            return t
        if any(k in low for k in ("artificial intelligence", "data analytics")) and "artificial intelligence" in tl:
            return t
        if any(k in low for k in ("sensor", "actuator", "iot")) and "internet of things" in tl:
            return t
        if any(k in low for k in ("plagiarism", "copying work", "citation", "copyright")) and "ethics" in tl:
            return t
    return best_t


def _guess_chapter_by_cues(blob: str, chapters: List[Dict[str, Any]]) -> Optional[int]:
    """Resolve unmistakable BIEK Class XI curriculum cues to their rightful chapter ID."""
    low = blob.lower()
    cue_groups = [
        (3, ("python", "for loop", "while loop", "bitwise", "indentation", "area of a triangle", "multiplication table", "type casting", "syntax error", "runtime error", "types of error", "greater number", "even or odd", "prints the grade", "day of the week", "positive number", "distinction", "temperature in celsius")),
        (1, ("discrete and continuous", "digital signal", "digital system", "logic gate", "nand gate", "k-map", "logic circuit", "sdlc", "agile", "waterfall", "osi layer", "tcp/ip", "truth table")),
        (2, ("decomposition", "abstraction", "pattern recognition", "algorithm correctness", "binary search", "linear search", "bubble sort", "selection sort", "arranging a collection", "what is algorithm")),
        (4, ("dbms", "database", "referential integrity", "er model", "er diagram", "primary key", "foreign key", "retrieve data", "junction table")),
        (5, ("sensor", "actuator", "iot", "artificial intelligence", "assistive technology", "screen reader", "smart irrigation", "primary source")),
        (6, ("digital literacy", "plagiarism", "copyright", "citation", "filetype:", "site:", "qualitative data", "quantitative data")),
    ]
    for target_ch_num, cues in cue_groups:
        if any(c in low for c in cues):
            for ch in chapters:
                if int(ch["chapter_number"]) == target_ch_num:
                    return int(ch["id"])
    return None


def import_pdf_into_practice_and_chapters(
    db: Database,
    pdf_path: Path,
    source_name: str = "",
    tesseract_cmd: str = "",
    force_best_chapter: bool = True,
) -> Dict[str, Any]:
    """
    Extract text (with OCR fallback if scanned) from `pdf_path`, split into MCQs, Short,
    and Long questions, match each question to its belonging Chapter & Topic, enrich solutions
    where available, and store in both `questions` and `practice_questions`.
    """
    chapters = db.get_chapters()
    profiles = build_chapter_profiles(chapters)
    label = source_name or pdf_path.stem

    text, _ocr_ok, _ocr_cnt = extract_full_pdf_text(
        pdf_path, use_ocr=True, custom_tesseract_path=tesseract_cmd
    )
    qs = parse_questions_from_text(
        text=text,
        paper_name=label,
        year="2027",
        source_type="biek_paper",
        source_url=str(pdf_path),
    )

    added_practice = 0
    added_bank = 0
    by_chapter: Dict[str, int] = {}

    for q in qs:
        blob = q["question_text"] + " " + " ".join(q.get("options", []))
        ch_id = _guess_chapter_by_cues(blob, chapters)
        if ch_id is None:
            min_sc = 0.35 if force_best_chapter else 1.4
            ch_id, _score = match_text_to_chapter(blob, profiles, min_score=min_sc)
        if ch_id is None and force_best_chapter and chapters:
            ch_id = chapters[0]["id"]

        ch_num = 0
        topic_name = "General Practice"
        ch_label = "Unsorted"

        if ch_id is not None:
            ch_obj = next((c for c in chapters if c["id"] == ch_id), None)
            if ch_obj:
                ch_num = int(ch_obj["chapter_number"])
                ch_label = f"Ch {ch_num}: {ch_obj['title']}"
                topic_name = _pick_best_topic(
                    q["question_text"], ch_obj.get("subtopics", []), ch_num
                )

        rich_ans = q.get("answer_text", "").strip()
        if not rich_ans:
            rich_ans = _lookup_model_paper_solution(
                q["question_text"], q["question_type"], q.get("options", [])
            )

        q["chapter_id"] = ch_id
        q["topic_name"] = topic_name
        q["answer_text"] = rich_ans
        q["is_new"] = False
        q["update_answer_if_exists"] = True

        if db.add_question_if_unique(q) is not None:
            added_bank += 1

        pq_h = _pq_hash(ch_num, topic_name, q["question_text"])
        inserted = db.add_practice_question_if_unique(
            {
                "chapter_id": ch_id,
                "chapter_number": ch_num,
                "topic_name": topic_name,
                "category": q.get("category") or classify_theory_or_coding(q["question_text"]),
                "question_type": q["question_type"],
                "marks": 1 if q["question_type"] == "MCQ" else (3 if q["question_type"] == "Short" else 10),
                "question_text": q["question_text"],
                "options": q.get("options", []),
                "answer_or_code": rich_ans,
                "source_ref": label,
                "normalized_hash": pq_h,
                "update_answer_if_exists": True,
            }
        )
        if inserted is not None:
            added_practice += 1
        by_chapter[ch_label] = by_chapter.get(ch_label, 0) + 1

    return {
        "total_extracted": len(qs),
        "added_practice": added_practice,
        "added_bank": added_bank,
        "by_chapter": by_chapter,
    }


def import_local_model_paper_if_present(db: Database, app_dir: Path, tesseract_cmd: str = "") -> int:
    """
    Parse any local BIEK 2027 New Book Model Paper PDF in `app_dir`, match questions
    to chapters & topics, and add them to the DB with complete structured solutions.
    """
    candidates = sorted(app_dir.glob("*Model*Paper*.pdf"))
    if not candidates:
        return 0

    added_total = 0
    for pdf_path in candidates:
        if "ii" in pdf_path.stem.lower() and " i " not in f" {pdf_path.stem.lower()} ":
            continue
        try:
            res = import_pdf_into_practice_and_chapters(
                db=db,
                pdf_path=pdf_path,
                source_name=pdf_path.stem,
                tesseract_cmd=tesseract_cmd,
                force_best_chapter=True,
            )
            added_total += int(res["added_bank"])
        except Exception:
            continue

    return added_total
