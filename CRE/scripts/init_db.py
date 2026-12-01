#!/usr/bin/env python3
"""
Appfasia CRE - Database Schema & Seed Initialization Script
Executes DDL schema synchronization and populates initial demo data for frontend testing.
Supports PostgreSQL (default) or SQLite (--sqlite) for local offline testing.
"""
import argparse
import asyncio
from datetime import date, datetime, timezone
from pathlib import Path
import sys

CRE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CRE_DIR))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from src.core.jwt import hash_password
from src.db.base import Base
from src.db.session import AsyncSessionLocal, engine
from src.models import (
    Guardian,
    PatientState,
    ResourceAtom,
)


async def init_database(use_sqlite: bool = False):
    print("=" * 60)
    print("Initializing Appfasia CRE Database Tables...")
    print("=" * 60)

    if use_sqlite:
        sqlite_path = CRE_DIR / "appfasia_dev.db"
        target_engine = create_async_engine(f"sqlite+aiosqlite:///{sqlite_path}", echo=False)
        target_sessionmaker = async_sessionmaker(bind=target_engine, class_=AsyncSession, expire_on_commit=False)
        print(f"Target Database: Local SQLite ({sqlite_path})")
    else:
        target_engine = engine
        target_sessionmaker = AsyncSessionLocal
        print("Target Database: PostgreSQL")

    # 1. Create tables
    try:
        async with target_engine.begin() as conn:
            print("Synchronizing SQLAlchemy metadata tables...")
            await conn.run_sync(Base.metadata.create_all)
        print("[OK] Schema synchronized successfully.")
    except Exception as e:
        print(f"[ERROR] Could not connect to database: {e}")
        if not use_sqlite:
            print("[HINT] If PostgreSQL is not running locally, execute with --sqlite for offline testing:")
            print("       python scripts/init_db.py --sqlite")
        return

    # 2. Populate Seed Data
    async with target_sessionmaker() as session:
        # Check if default demo guardian exists
        stmt = select(Guardian).where(Guardian.email == "tutor.demo@appfasia.org")
        res = await session.execute(stmt)
        guardian = res.scalars().first()

        if not guardian:
            print("Creating default demo Guardian (tutor.demo@appfasia.org / Password123!)...")
            guardian = Guardian(
                guardian_id="GRD_DEMO_DEFAULT",
                email="tutor.demo@appfasia.org",
                hashed_password=hash_password("Password123!"),
                full_name="Carlos Gomez (Tutor Demo)",
                phone="+5491123456789",
            )
            session.add(guardian)
            await session.commit()
            await session.refresh(guardian)
            print("[OK] Guardian created with ID:", guardian.guardian_id)
        else:
            print("[INFO] Default Guardian already exists:", guardian.guardian_id)

        # Check demo patients
        demo_patients = [
            {
                "patient_id": "PAT_LUCAS_01",
                "first_name": "Lucas",
                "last_name": "Gómez",
                "birth_date": date(2022, 4, 15),
                "diagnosis_notes": "Afasia expresiva infantil leve. Buen nivel receptivo.",
                "current_level": 2,
                "guardian_id": guardian.guardian_id,
                "avatar_id": "avatar_explorer",
            },
            {
                "patient_id": "PAT_SOFIA_02",
                "first_name": "Sofía",
                "last_name": "Gómez",
                "birth_date": date(2023, 2, 20),
                "diagnosis_notes": "Dislalia en fonemas oclusivos. Iniciando estimulación temprana.",
                "current_level": 1,
                "guardian_id": guardian.guardian_id,
                "avatar_id": "avatar_astronaut",
            },
        ]

        for p_data in demo_patients:
            stmt = select(PatientState).where(PatientState.patient_id == p_data["patient_id"])
            res = await session.execute(stmt)
            patient = res.scalars().first()
            if not patient:
                print(f"Creating demo patient: {p_data['first_name']} ({p_data['patient_id']})...")
                patient = PatientState(
                    patient_id=p_data["patient_id"],
                    first_name=p_data["first_name"],
                    last_name=p_data["last_name"],
                    birth_date=p_data["birth_date"],
                    diagnosis_notes=p_data["diagnosis_notes"],
                    current_level=p_data["current_level"],
                    consecutive_deficitary_count=0,
                    active_lag_tickets=[],
                    guardian_id=p_data["guardian_id"],
                    avatar_id=p_data["avatar_id"],
                    is_active=True,
                )
                session.add(patient)
            else:
                print(f"[INFO] Demo patient {p_data['patient_id']} already exists.")

        # Check base fonoaudiological atoms
        atom_count_stmt = select(ResourceAtom)
        atom_res = await session.execute(atom_count_stmt)
        atoms = atom_res.scalars().all()
        print(f"[INFO] Master dictionary atom count: {len(atoms)}")

        await session.commit()

    print("=" * 60)
    print("Database initialization finished successfully!")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialize Appfasia CRE database tables and seeds.")
    parser.add_argument("--sqlite", action="store_true", help="Initialize local SQLite database (appfasia_dev.db)")
    args = parser.parse_args()
    asyncio.run(init_database(use_sqlite=args.sqlite))
