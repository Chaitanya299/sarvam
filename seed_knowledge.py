"""
Seed Pinecone Knowledge Base
Populate Pinecone with RK Hospital appointment booking knowledge base.
"""
from modules.vector_store import upsert_documents

# RK Hospital appointment booking knowledge base
hospital_knowledge = [
    # Appointment Booking Process
    {
        "id": "booking_process_001",
        "text": "To book an appointment at RK Hospital, please provide: your full name, preferred doctor or department, desired date and time, contact phone number, and brief reason for visit. Our AI assistant will collect this information conversationally.",
        "metadata": {
            "category": "booking",
            "topic": "process",
            "source": "manual"
        }
    },
    {
        "id": "booking_process_002",
        "text": "After booking, you'll receive a confirmation. Our hospital staff will contact you within 24 hours to confirm your appointment slot and provide any pre-visit instructions.",
        "metadata": {
            "category": "booking",
            "topic": "confirmation",
            "source": "manual"
        }
    },
    {
        "id": "booking_process_003",
        "text": "To reschedule or cancel an appointment, please call our main number during business hours: Monday-Friday 8 AM to 6 PM, Saturday 9 AM to 2 PM. Closed on Sundays.",
        "metadata": {
            "category": "booking",
            "topic": "changes",
            "source": "manual"
        }
    },
    
    # Available Doctors & Departments
    {
        "id": "doctors_001",
        "text": "RK Hospital has General Physicians available for common health concerns, routine check-ups, and general medical consultations. Best for: fever, cough, cold, general health issues.",
        "metadata": {
            "category": "doctors",
            "topic": "general_physician",
            "source": "manual"
        }
    },
    {
        "id": "doctors_002",
        "text": "Our Cardiology department specializes in heart health. Cardiologists treat: chest pain, high blood pressure, heart disease, irregular heartbeat, and cardiovascular conditions. ECG and stress tests available.",
        "metadata": {
            "category": "doctors",
            "topic": "cardiology",
            "source": "manual"
        }
    },
    {
        "id": "doctors_003",
        "text": "Dental services at RK Hospital include: teeth cleaning, fillings, root canals, tooth extraction, and cosmetic dentistry. Our dentists handle cavities, gum disease, and oral health issues.",
        "metadata": {
            "category": "doctors",
            "topic": "dentistry",
            "source": "manual"
        }
    },
    {
        "id": "doctors_004",
        "text": "Orthopedic specialists treat bone, joint, and muscle problems. We handle: fractures, arthritis, back pain, sports injuries, joint replacement, and mobility issues.",
        "metadata": {
            "category": "doctors",
            "topic": "orthopedics",
            "source": "manual"
        }
    },
    {
        "id": "doctors_005",
        "text": "Pediatric care for infants, children, and adolescents. Our pediatricians provide: vaccinations, growth monitoring, childhood illness treatment, and developmental assessments.",
        "metadata": {
            "category": "doctors",
            "topic": "pediatrics",
            "source": "manual"
        }
    },
    {
        "id": "doctors_006",
        "text": "ENT (Ear, Nose, Throat) specialists treat: ear infections, hearing problems, sinus issues, throat infections, tonsillitis, and nasal allergies. We also perform minor ENT procedures.",
        "metadata": {
            "category": "doctors",
            "topic": "ent",
            "source": "manual"
        }
    },
    
    # Hospital Facilities & Services
    {
        "id": "facilities_001",
        "text": "RK Hospital offers: 24/7 emergency services, in-house pharmacy, diagnostic lab (blood tests, X-rays, ultrasound), ambulance service, and patient admission facilities.",
        "metadata": {
            "category": "facilities",
            "topic": "services",
            "source": "manual"
        }
    },
    {
        "id": "facilities_002",
        "text": "Our diagnostic center provides: blood tests, urine tests, ECG, X-rays, ultrasound, CT scans, and MRI. Most test results available within 24 hours. Fasting requirements vary by test.",
        "metadata": {
            "category": "facilities",
            "topic": "diagnostics",
            "source": "manual"
        }
    },
    {
        "id": "facilities_003",
        "text": "Hospital visiting hours: 10 AM to 12 PM and 4 PM to 7 PM daily. Only 2 visitors per patient allowed. Children under 12 not permitted in ICU areas.",
        "metadata": {
            "category": "facilities",
            "topic": "visiting",
            "source": "manual"
        }
    },
    
    # Insurance & Payment
    {
        "id": "payment_001",
        "text": "We accept all major health insurance plans. Please bring your insurance card and photo ID to your appointment. Verify coverage with your insurance provider before visit.",
        "metadata": {
            "category": "payment",
            "topic": "insurance",
            "source": "manual"
        }
    },
    {
        "id": "payment_002",
        "text": "Payment methods accepted: cash, credit/debit cards, UPI, health insurance. Payment due at time of service unless using insurance. Ask about payment plans for larger bills.",
        "metadata": {
            "category": "payment",
            "topic": "methods",
            "source": "manual"
        }
    },
    {
        "id": "payment_003",
        "text": "Consultation fees vary by department: General Physician ₹500, Specialists ₹800-1200, Diagnostic tests extra. Emergency services available 24/7 with additional charges.",
        "metadata": {
            "category": "payment",
            "topic": "fees",
            "source": "manual"
        }
    },
    
    # What to Bring
    {
        "id": "preparation_001",
        "text": "For your first visit, please bring: government-issued photo ID, health insurance card (if applicable), list of current medications, previous medical records if available, and any relevant test results.",
        "metadata": {
            "category": "preparation",
            "topic": "first_visit",
            "source": "manual"
        }
    },
    {
        "id": "preparation_002",
        "text": "If you've been referred by another doctor, please bring the referral letter and any recent test results. This helps our doctors understand your medical history better.",
        "metadata": {
            "category": "preparation",
            "topic": "referrals",
            "source": "manual"
        }
    },
    {
        "id": "preparation_003",
        "text": "Arrive 15 minutes early for registration and paperwork. Fasting may be required for certain blood tests - we'll inform you when booking if needed.",
        "metadata": {
            "category": "preparation",
            "topic": "arrival",
            "source": "manual"
        }
    },
    
    # Emergency Information
    {
        "id": "emergency_001",
        "text": "For medical emergencies: Call 108 (ambulance) or come directly to our 24/7 emergency department. Emergency cases include: severe chest pain, difficulty breathing, severe bleeding, or loss of consciousness.",
        "metadata": {
            "category": "emergency",
            "topic": "urgent_care",
            "source": "official"
        }
    },
    {
        "id": "emergency_002",
        "text": "Our emergency department is staffed 24/7 with doctors and nurses. For life-threatening emergencies, do not wait for an appointment - come immediately or call 108.",
        "metadata": {
            "category": "emergency",
            "topic": "urgent_care",
            "source": "official"
        }
    },
    
    # Hospital Policies
    {
        "id": "policies_001",
        "text": "Please arrive on time for your appointment. Late arrivals may need to reschedule. If you need to cancel, please notify us at least 24 hours in advance.",
        "metadata": {
            "category": "policies",
            "topic": "appointments",
            "source": "manual"
        }
    },
    {
        "id": "policies_002",
        "text": "Hospital is a smoke-free environment. Mobile phones must be on silent mode. Please respect patient privacy and follow staff instructions at all times.",
        "metadata": {
            "category": "policies",
            "topic": "conduct",
            "source": "manual"
        }
    },
    {
        "id": "policies_003",
        "text": "Medical records are confidential and protected. You can request copies of your records by submitting a written request at the records department with valid ID.",
        "metadata": {
            "category": "policies",
            "topic": "records",
            "source": "manual"
        }
    },
]


def main():
    """Seed Pinecone with RK Hospital appointment booking knowledge."""
    print("=" * 60)
    print("Seeding Pinecone Knowledge Base - RK Hospital")
    print("=" * 60)
    print()
    
    print(f"Preparing to upload {len(hospital_knowledge)} documents...")
    print()
    
    # Upload documents
    successful, failed = upsert_documents(hospital_knowledge)
    
    print()
    print("=" * 60)
    print("Results")
    print("=" * 60)
    print(f"✓ Successfully uploaded: {successful} documents")
    print(f"✗ Failed to upload: {failed} documents")
    print()
    
    if failed == 0:
        print("🎉 Knowledge base seeded successfully!")
        print()
        print("You can now test RAG by calling the agent and asking about:")
        print("- Available doctors and departments")
        print("- Booking appointment process")
        print("- Hospital facilities and services")
        print("- Payment and insurance information")
    else:
        print("⚠️  Some documents failed to upload. Check logs above.")
    
    print()
    
    # Show sample query
    print("Testing retrieval...")
    from modules.vector_store import query_similar
    
    test_queries = [
        "I need to see a cardiologist",
        "What doctors are available?",
        "What should I bring to my appointment?"
    ]
    
    for query in test_queries:
        print(f"\nQuery: '{query}'")
        results = query_similar(query, top_k=2)
        if results:
            print(f"  Top match: {results[0]['text'][:100]}...")
            print(f"  Score: {results[0]['score']:.3f}")
        else:
            print("  No results found")
    
    print()


if __name__ == "__main__":
    main()
