from __future__ import annotations

import argparse
import asyncio
import json
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import selectinload

import app.core.database as db_module
from app.core.security import hash_password, utc_now
from app.models.friendship import Friendship
from app.models.trip import Trip
from app.models.trip_avoid_zone import TripAvoidZone
from app.models.trip_stop import TripStop
from app.models.user import User


async def _create_user(name: str, email: str, password: str, verified: bool, car_capacity: int) -> None:
    email = email.strip().lower()
    async with db_module.SessionLocal() as db:
        existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if existing is not None:
            print(f"User {email} already exists (id={existing.id}).")
            return
        user = User(
            name=name.strip(),
            email=email,
            password_hash=hash_password(password),
            default_car_capacity=max(1, min(9, car_capacity)),
            email_verified_at=utc_now() if verified else None,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        print(f"Created user id={user.id} email={user.email} verified={verified}")


async def _make_friends(email_a: str, email_b: str) -> None:
    email_a = email_a.strip().lower()
    email_b = email_b.strip().lower()
    async with db_module.SessionLocal() as db:
        ua = (await db.execute(select(User).where(User.email == email_a))).scalar_one_or_none()
        ub = (await db.execute(select(User).where(User.email == email_b))).scalar_one_or_none()
        if ua is None or ub is None:
            raise SystemExit(f"User not found: {email_a if ua is None else email_b}")
        if ua.id == ub.id:
            raise SystemExit("Cannot make a user friends with themselves.")

        stmt = select(Friendship).where(
            or_(
                and_(Friendship.requester_id == ua.id, Friendship.addressee_id == ub.id),
                and_(Friendship.requester_id == ub.id, Friendship.addressee_id == ua.id),
            )
        )
        existing = (await db.execute(stmt)).scalar_one_or_none()
        now = utc_now()
        if existing is not None:
            existing.status = "accepted"
            existing.responded_at = now
        else:
            db.add(
                Friendship(
                    requester_id=ua.id,
                    addressee_id=ub.id,
                    status="accepted",
                    responded_at=now,
                )
            )
        await db.commit()
        print(f"Friendship accepted between {email_a} (id={ua.id}) and {email_b} (id={ub.id}).")


async def _seed_demo(trip_id: int | None, clone_for: str | None) -> None:
    completed_at = utc_now() - timedelta(days=40)
    async with db_module.SessionLocal() as db:
        if clone_for:
            owner = (await db.execute(select(User).where(User.email == clone_for.strip().lower()))).scalar_one_or_none()
            if owner is None:
                raise SystemExit(f"User not found: {clone_for}")
            if trip_id is not None:
                src = (
                    await db.execute(
                        select(Trip)
                        .options(selectinload(Trip.stops), selectinload(Trip.avoid_zones))
                        .where(Trip.id == trip_id)
                    )
                ).scalar_one_or_none()
                if src is None:
                    raise SystemExit(f"Trip {trip_id} not found.")
                demo = Trip(
                    creator_id=owner.id,
                    title=f"{src.title} (Souvenir)",
                    summary=src.summary,
                    transport_mode=src.transport_mode,
                    max_passengers=src.max_passengers,
                    start_label=src.start_label,
                    start_lat=src.start_lat,
                    start_lng=src.start_lng,
                    end_label=src.end_label,
                    end_lat=src.end_lat,
                    end_lng=src.end_lng,
                    max_distance_meters=src.max_distance_meters,
                    max_duration_seconds=src.max_duration_seconds,
                    total_distance_meters=src.total_distance_meters,
                    total_duration_seconds=src.total_duration_seconds,
                    bbox_json=src.bbox_json,
                    route_geojson=src.route_geojson,
                    valhalla_response=src.valhalla_response,
                    status="completed",
                    completed_at=completed_at,
                    scheduled_end_at=completed_at,
                    llm_model_used=src.llm_model_used or "seed",
                )
                db.add(demo)
                await db.flush()
                for s in src.stops:
                    db.add(
                        TripStop(
                            trip_id=demo.id,
                            poi_id=s.poi_id,
                            position=s.position,
                            name=s.name,
                            category=s.category,
                            latitude=s.latitude,
                            longitude=s.longitude,
                            ai_story=s.ai_story,
                            suggested_duration_minutes=s.suggested_duration_minutes,
                            distance_from_prev_meters=s.distance_from_prev_meters,
                            duration_from_prev_seconds=s.duration_from_prev_seconds,
                            image_url=s.image_url,
                            wikipedia_url=s.wikipedia_url,
                        )
                    )
                for z in src.avoid_zones:
                    db.add(
                        TripAvoidZone(
                            trip_id=demo.id,
                            created_by=owner.id,
                            label=z.label,
                            reason_category=z.reason_category,
                            reason_details=z.reason_details,
                            polygon_geojson=z.polygon_geojson,
                        )
                    )
                await db.commit()
                print(f"Cloned demo past trip id={demo.id} for {owner.email} (completed_at={completed_at.isoformat()})")
                return

            # Create a standalone demo trip in Auvergne
            route = {
                "type": "LineString",
                "coordinates": [[3.087025, 45.777222], [2.964201, 45.772011], [3.087025, 45.777222]],
            }
            demo = Trip(
                creator_id=owner.id,
                title="Boucle des Volcans d'Auvergne (Souvenir)",
                summary="Escapade passée autour de la Chaîne des Puys.",
                transport_mode="car",
                max_passengers=owner.default_car_capacity,
                start_label="Clermont-Ferrand",
                start_lat=Decimal("45.7772220"),
                start_lng=Decimal("3.0870250"),
                end_label="Clermont-Ferrand",
                end_lat=Decimal("45.7772220"),
                end_lng=Decimal("3.0870250"),
                max_distance_meters=90000,
                max_duration_seconds=14400,
                total_distance_meters=82400,
                total_duration_seconds=5940,
                bbox_json=[2.964201, 45.772011, 3.087025, 45.777222],
                route_geojson=json.dumps(route),
                valhalla_response=json.dumps({"trip": {"legs": [], "summary": {"length": 82.4, "time": 5940}}}),
                status="completed",
                completed_at=completed_at,
                scheduled_end_at=completed_at,
                llm_model_used="seed",
            )
            db.add(demo)
            await db.flush()
            db.add(
                TripStop(
                    trip_id=demo.id,
                    position=1,
                    name="Puy de Dôme",
                    category="viewpoint",
                    latitude=Decimal("45.7720110"),
                    longitude=Decimal("2.9642010"),
                    ai_story="Panorama à 360° sur la chaîne volcanique.",
                    suggested_duration_minutes=45,
                    distance_from_prev_meters=15400,
                    duration_from_prev_seconds=1400,
                )
            )
            await db.commit()
            print(f"Created demo past trip id={demo.id} for {owner.email} (completed_at={completed_at.isoformat()})")
            return

        if trip_id is None:
            raise SystemExit("Provide --trip-id and/or --clone-for.")
        trip = (await db.execute(select(Trip).where(Trip.id == trip_id))).scalar_one_or_none()
        if trip is None:
            raise SystemExit(f"Trip {trip_id} not found.")
        trip.status = "completed"
        trip.completed_at = completed_at
        trip.updated_at = utc_now()
        await db.commit()
        print(f"Trip id={trip.id} marked completed at {completed_at.isoformat()}")


def main() -> None:
    parser = argparse.ArgumentParser(description="TripMaker Admin CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_create = sub.add_parser("create-user", help="Create a user account")
    p_create.add_argument("--name", required=True)
    p_create.add_argument("--email", required=True)
    p_create.add_argument("--password", required=True)
    p_create.add_argument("--verified", action="store_true")
    p_create.add_argument("--car-capacity", type=int, default=5)

    p_friends = sub.add_parser("make-friends", help="Create accepted friendship between two users")
    p_friends.add_argument("email_a")
    p_friends.add_argument("email_b")

    p_seed = sub.add_parser("seed-demo", help="Backdate a trip or clone a past-recap demo trip")
    p_seed.add_argument("--trip-id", type=int, default=None)
    p_seed.add_argument("--clone-for", default=None)

    args = parser.parse_args()
    if args.command == "create-user":
        asyncio.run(_create_user(args.name, args.email, args.password, args.verified, args.car_capacity))
    elif args.command == "make-friends":
        asyncio.run(_make_friends(args.email_a, args.email_b))
    elif args.command == "seed-demo":
        asyncio.run(_seed_demo(args.trip_id, args.clone_for))


if __name__ == "__main__":
    main()
