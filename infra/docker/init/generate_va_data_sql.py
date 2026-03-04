#!/usr/bin/env python3
"""
Generate VA Data SQL File - NO DATABASE CONNECTION

This script generates a SQL file with VA data for ALL patients.
Much simpler - just creates SQL, doesn't connect to database.

Usage:
    python3 generate_va_data_sql.py

Output:
    va_data_insert.sql (ready to load into database)
"""

import random
from datetime import datetime, timedelta

random.seed(42)

# Reference data
BRANCHES = ['ARMY', 'NAVY', 'AIR_FORCE', 'MARINE_CORPS', 'COAST_GUARD']
UNITS = {
    'ARMY': ['1st Infantry Division', '101st Airborne', '82nd Airborne', '10th Mountain Division', '3rd Infantry Division'],
    'MARINE_CORPS': ['1st Marine Division', '2nd Marine Division', '3rd Marine Division', '1st Marine Expeditionary Force'],
    'NAVY': ['USS Enterprise', 'USS Nimitz', 'SEAL Team 6', 'Naval Air Station'],
    'AIR_FORCE': ['1st Fighter Wing', '366th Fighter Wing', '89th Airlift Wing', 'Special Operations Wing'],
    'COAST_GUARD': ['Coast Guard Cutter', 'Coast Guard Station', 'Coast Guard Air Station'],
}
VBA_CODES = ['9411', '9434', '7913', '7101', '7005', '6100', '6260', '5237', '5242', '5260', '5003', '8520', '6602', '6604', '7800']
RATING_PERCENTAGES = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
PROVIDERS = ['Dr. Smith', 'Dr. Johnson', 'Dr. Williams', 'Dr. Brown', 'Dr. Jones', 'Dr. Garcia', 'Dr. Miller', 'Dr. Davis']

def generate_service_date(dob_str, theater):
    """Generate realistic service dates based on DOB and theater."""
    dob = datetime.strptime(dob_str, '%Y-%m-%d')
    min_start = dob + timedelta(days=18*365)

    if theater == 'Vietnam':
        theater_start = datetime(1962, 1, 9)
        theater_end = datetime(1975, 5, 7)
    elif theater == 'Gulf War':
        theater_start = datetime(1990, 8, 2)
        theater_end = datetime(1991, 2, 28)
    elif theater == 'Iraq':
        theater_start = datetime(2003, 3, 20)
        theater_end = datetime(2011, 12, 15)
    elif theater == 'Afghanistan':
        theater_start = datetime(2001, 10, 7)
        theater_end = datetime(2021, 8, 30)
    else:  # Peacetime
        theater_start = datetime(1980, 1, 1)
        theater_end = datetime(2020, 1, 1)

    if min_start > theater_end:
        return None, None, None

    start = max(min_start, theater_start)
    start = start + timedelta(days=random.randint(0, 365*3))

    if start > theater_end:
        return None, None, None

    duration = random.randint(2, 8) * 365
    end = min(start + timedelta(days=duration), theater_end + timedelta(days=365*2))

    return start.strftime('%Y-%m-%d'), end.strftime('%Y-%m-%d'), theater

def main():
    print("=" * 70)
    print("GENERATING VA DATA SQL FILE")
    print("=" * 70)
    print()

    # Read patient data from existing SQL file
    print("📖 Reading patient data from generated_data_1000_patients.sql...")

    patients = []
    encounters = []

    with open('generated_data_1000_patients.sql', 'r') as f:
        for line in f:
            if line.startswith("INSERT INTO patients"):
                # Extract patient_id and date_of_birth
                # Format: INSERT INTO patients (...) VALUES ('id', 'mrn', 'first', 'last', 'YYYY-MM-DD', ...);
                parts = line.split("VALUES")[1].strip()
                values = parts.split("'")
                if len(values) > 10:
                    patient_id = values[1]
                    dob = values[9]  # date_of_birth is 5th field
                    patients.append((patient_id, dob))

            elif line.startswith("INSERT INTO encounters"):
                # Extract encounter_id, patient_id, encounter_date
                parts = line.split("VALUES")[1].strip()
                values = parts.split("'")
                if len(values) > 6:
                    encounter_id = values[1]
                    patient_id = values[3]
                    encounters.append((encounter_id, patient_id))

    print(f"  Found {len(patients)} patients")
    print(f"  Found {len(encounters)} encounters")
    print()

    # ALL patients are veterans (100%)
    veterans = patients
    print(f"💪 Making ALL {len(veterans)} patients veterans (100% coverage)")
    print()

    # Open output file
    output_file = 'va_data_insert.sql'
    with open(output_file, 'w') as f:
        f.write("-- VA Data for Healthcare AI Capstone\n")
        f.write(f"-- Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"-- Total patients: {len(patients)}\n")
        f.write(f"-- All patients converted to veterans: {len(veterans)}\n")
        f.write("\n")

        # Track veteran data
        veteran_data = {}

        # Generate military service records
        print("⚔️  Generating military service records...")
        service_count = 0

        for patient_id, dob in veterans:
            # Calculate age
            age = (datetime.now() - datetime.strptime(dob, '%Y-%m-%d')).days / 365

            if age >= 70:
                theater = random.choice(['Vietnam', 'Peacetime', 'Korea'])
            elif age >= 55:
                theater = random.choice(['Gulf War', 'Peacetime', 'Vietnam'])
            elif age >= 35:
                theater = random.choice(['Iraq', 'Afghanistan', 'Gulf War', 'Peacetime'])
            else:
                theater = random.choice(['Afghanistan', 'Iraq', 'Peacetime'])

            start_date, end_date, actual_theater = generate_service_date(dob, theater)
            if not start_date:
                actual_theater = 'Peacetime'
                start_date = (datetime.strptime(dob, '%Y-%m-%d') + timedelta(days=18*365 + random.randint(0, 365*5))).strftime('%Y-%m-%d')
                end_date = (datetime.strptime(start_date, '%Y-%m-%d') + timedelta(days=random.randint(2, 8)*365)).strftime('%Y-%m-%d')

            branch = random.choice(BRANCHES)
            unit = random.choice(UNITS.get(branch, ['Unknown Unit']))
            combat = actual_theater in ['Vietnam', 'Iraq', 'Afghanistan', 'Gulf War', 'Korea']

            f.write(f"INSERT INTO military_service (patient_id, branch, service_start_date, service_end_date, service_type, discharge_type, primary_unit, theater, combat_exposure, verified) VALUES ('{patient_id}', '{branch}', '{start_date}', '{end_date}', 'ACTIVE_DUTY', 'HONORABLE', '{unit}', '{actual_theater}', {str(combat).lower()}, true);\n")

            veteran_data[patient_id] = {
                'theater': actual_theater,
                'combat': combat,
                'disabilities': []
            }

            service_count += 1
            if service_count % 100 == 0:
                print(f"  Progress: {service_count}/{len(veterans)}...")

        print(f"  ✅ Generated {service_count} military service records")
        print()

        # Generate rated disabilities
        print("🏥 Generating rated disabilities...")
        disability_count = 0

        for patient_id, data in veteran_data.items():
            num_disabilities = random.randint(1, 4)
            codes_used = []

            if data['combat'] and random.random() < 0.7:
                codes_used.append('9411')  # PTSD

            if data['theater'] == 'Vietnam' and random.random() < 0.6:
                ao_codes = ['7913', '7101', '7005']
                codes_used.append(random.choice(ao_codes))

            while len(codes_used) < num_disabilities:
                code = random.choice(VBA_CODES)
                if code not in codes_used:
                    codes_used.append(code)

            for code in codes_used:
                rating = random.choice(RATING_PERCENTAGES)

                if data['theater'] == 'Vietnam' and code in ['7913', '7101', '7005']:
                    conn_type = 'PRESUMPTIVE'
                    presumptive = "'Agent Orange'"
                elif code == '9411' and data['combat']:
                    conn_type = 'DIRECT'
                    presumptive = 'NULL'
                else:
                    conn_type = random.choice(['DIRECT', 'SECONDARY'])
                    presumptive = 'NULL'

                eff_date = (datetime.now() - timedelta(days=random.randint(365, 365*10))).strftime('%Y-%m-%d')

                f.write(f"INSERT INTO rated_disabilities (patient_id, vba_code, rating_percentage, effective_date, connection_type, presumptive_basis, status) VALUES ('{patient_id}', '{code}', {rating}, '{eff_date}', '{conn_type}', {presumptive}, 'ACTIVE');\n")

                disability_count += 1
                data['disabilities'].append(code)

            if disability_count % 500 == 0:
                print(f"  Progress: {disability_count}...")

        print(f"  ✅ Generated {disability_count} rated disabilities")
        print()

        # Generate special authorities
        print("🔐 Generating special authorities...")
        authority_count = 0

        for patient_id, data in veteran_data.items():
            authorities = []

            if data['combat']:
                authorities.append('COMBAT_VETERAN')

            if data['theater'] == 'Vietnam' and random.random() < 0.8:
                authorities.append('AGENT_ORANGE')

            if data['theater'] in ['Iraq', 'Afghanistan'] and random.random() < 0.5:
                authorities.append('TOXIC_AIRBORNE_HAZARDS')

            if random.random() < 0.05:
                authorities.append('CAMP_LEJEUNE')

            for auth in authorities:
                location = data['theater'] if auth != 'CAMP_LEJEUNE' else 'Camp Lejeune, NC'
                f.write(f"INSERT INTO special_authorities (patient_id, authority_type, verified, exposure_location, status) VALUES ('{patient_id}', '{auth}', true, '{location}', 'ACTIVE') ON CONFLICT (patient_id, authority_type) DO NOTHING;\n")
                authority_count += 1

        print(f"  ✅ Generated {authority_count} special authority records")
        print()

        # Generate VA eligibility
        print("🎖️  Generating VA eligibility records...")
        eligibility_count = 0

        for patient_id, data in veteran_data.items():
            num_disabilities = len(data['disabilities'])
            combined = min(100, num_disabilities * random.randint(15, 35))

            if combined >= 50:
                priority = 1
                means_test = 'NOT_REQUIRED_SC_50_PLUS'
                eligibility = f'SC {combined}% or Greater'
            elif combined >= 30:
                priority = 2
                means_test = 'COPAY_REQUIRED'
                eligibility = f'SC {combined}%'
            elif combined > 0:
                priority = random.choice([3, 4, 5])
                means_test = 'COPAY_REQUIRED'
                eligibility = f'SC {combined}%'
            else:
                priority = random.choice([5, 6, 7, 8])
                means_test = 'REQUIRED'
                eligibility = 'NSC Veteran'

            enroll_date = (datetime.now() - timedelta(days=random.randint(365, 365*15))).strftime('%Y-%m-%d')
            icn = f"{random.randint(1000000000, 9999999999)}V{random.randint(100000, 999999)}"

            f.write(f"INSERT INTO va_eligibility (patient_id, primary_eligibility, enrollment_date, priority_group, enrollment_status, combined_sc_percentage, means_test_status, icn) VALUES ('{patient_id}', '{eligibility}', '{enroll_date}', {priority}, 'ENROLLED', {combined}, '{means_test}', '{icn}') ON CONFLICT (patient_id) DO NOTHING;\n")
            eligibility_count += 1

        print(f"  ✅ Generated {eligibility_count} VA eligibility records")
        print()

        # Generate service connection determinations
        print("📋 Generating service connection determinations...")
        determination_count = 0

        veteran_ids = set(veteran_data.keys())
        veteran_encounters = [(e, p) for e, p in encounters if p in veteran_ids]

        print(f"  Processing {len(veteran_encounters)} veteran encounters...")

        for enc_id, patient_id in veteran_encounters[:5000]:  # Limit to 5000
            data = veteran_data.get(patient_id, {})
            has_disabilities = len(data.get('disabilities', [])) > 0

            sc_related = has_disabilities and random.random() < 0.7
            ao_related = data.get('theater') == 'Vietnam' and random.random() < 0.4
            toxic_related = data.get('theater') in ['Iraq', 'Afghanistan'] and random.random() < 0.3

            confidence = round(random.uniform(0.65, 0.99), 4)

            # MORE PENDING records for workflow queue
            if confidence > 0.9:
                review_status = random.choice(['APPROVED', 'PENDING'])
            elif confidence > 0.75:
                review_status = random.choice(['APPROVED', 'PENDING', 'PENDING'])
            else:
                review_status = random.choice(['PENDING', 'PENDING', 'NEEDS_CORRECTION'])

            provider = random.choice(PROVIDERS)

            f.write(f"INSERT INTO service_connection_determinations (encounter_id, patient_id, related_to_sc_disability, related_to_agent_orange, related_to_toxic_airborne_hazards, ai_recommended_sc_related, ai_confidence_score, review_status, documenting_provider) VALUES ('{enc_id}', '{patient_id}', {str(sc_related).lower()}, {str(ao_related).lower()}, {str(toxic_related).lower()}, {str(sc_related).lower()}, {confidence}, '{review_status}', '{provider}') ON CONFLICT (encounter_id) DO NOTHING;\n")

            determination_count += 1
            if determination_count % 1000 == 0:
                print(f"  Progress: {determination_count}...")

        print(f"  ✅ Generated {determination_count} service connection determinations")
        print()

        # Generate clinical reminders
        print("⏰ Generating clinical reminders...")
        reminder_count = 0

        reminder_types = [
            ('Diabetes A1C Follow-up', 'SC_FOLLOW_UP', '7913'),
            ('PTSD Screening Due', 'SCREENING', '9411'),
            ('Hypertension Check', 'FOLLOW_UP', '7101'),
            ('Annual Physical', 'ANNUAL_EXAM', None),
            ('Medication Review', 'MEDICATION_REVIEW', None),
            ('Hearing Test', 'SCREENING', '6100'),
        ]

        # Generate for 50% of veterans
        reminder_veterans = random.sample(list(veteran_data.items()), min(500, len(veteran_data) // 2))

        for patient_id, data in reminder_veterans:
            num_reminders = random.randint(1, 3)
            selected = random.sample(reminder_types, num_reminders)

            for name, rtype, vba_code in selected:
                sc_related = vba_code is not None and vba_code in data.get('disabilities', [])

                days_past = random.randint(-90, 60)
                due_date = (datetime.now() + timedelta(days=days_past)).strftime('%Y-%m-%d')
                status = 'OVERDUE' if days_past < 0 else 'DUE'

                f.write(f"INSERT INTO clinical_reminders (patient_id, reminder_name, reminder_type, sc_related, due_date, status) VALUES ('{patient_id}', '{name}', '{rtype}', {str(sc_related).lower()}, '{due_date}', '{status}');\n")
                reminder_count += 1

        print(f"  ✅ Generated {reminder_count} clinical reminders")
        print()

    print("=" * 70)
    print(f"🎉 SUCCESS! SQL file generated: {output_file}")
    print("=" * 70)
    print()
    print("📊 Summary:")
    print(f"  Military service:        {service_count}")
    print(f"  Rated disabilities:      {disability_count}")
    print(f"  Special authorities:     {authority_count}")
    print(f"  VA eligibility:          {eligibility_count}")
    print(f"  SC determinations:       {determination_count}")
    print(f"  Clinical reminders:      {reminder_count}")
    print()
    print("💾 To load into database:")
    print(f"  cd ../../infra/docker")
    print(f"  docker cp ../../mcp-server/query/{output_file} capstone-database:/tmp/")
    print(f"  docker exec capstone-database psql -U dev -d healthcare -f /tmp/{output_file}")
    print()

if __name__ == "__main__":
    main()
