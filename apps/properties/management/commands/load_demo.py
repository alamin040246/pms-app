from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import BuiltinRole, PropertyMembership, User
from apps.guests.models import Guest
from apps.inventory.models import Floor, HousekeepingState, Room, RoomType
from apps.properties.models import Property, PropertySettings
from apps.finance.models import Expense, ExpenseCategory, ExpenseHistory
from apps.reservations.models import (
    BookingSource,
    Folio,
    Reservation,
    ReservationSegment,
    ReservationStatus,
)


ROOM_PLAN = {
    'STD': list(range(401, 410)),
    'DLX': list(range(410, 416)) + list(range(503, 509)),
    'FAM': [501, 502, 509, 510],
    'EXE': list(range(511, 515)),
}

ROOM_TYPES = [
    ('STD', 'Standard Twin', 5500, 2, False),
    ('DLX', 'Deluxe King', 8000, 2, False),
    ('FAM', 'Family Room', 9500, 4, False),
    ('EXE', 'Executive Suite', 11000, 3, False),
    ('HALL', 'Event Hall', 45000, 200, True),
]


class Command(BaseCommand):
    help = 'Seed Hotel Shapla demo property (subset from bedlu.html prototype).'

    def _seed_sample_expenses(self, prop, admin_user):
        today = timezone.localdate()
        samples = [
            (
                'EXP-001',
                ExpenseCategory.UTIL,
                today - timedelta(days=12),
                'DESCO electricity · September',
                Decimal('12400'),
                'DESCO',
                True,
                'cash',
                '',
            ),
            (
                'EXP-002',
                ExpenseCategory.STAFF,
                today - timedelta(days=5),
                'Overtime · Eid rush',
                Decimal('3500'),
                'Staff payroll',
                False,
                '',
                '',
            ),
        ]
        actor = admin_user.display_name or admin_user.email
        for (
            number,
            category,
            expense_date,
            description,
            amount,
            payee,
            is_paid,
            pay_method,
            pay_txn,
        ) in samples:
            if Expense.objects.filter(property=prop, number=number).exists():
                continue
            exp = Expense.objects.create(
                property=prop,
                number=number,
                category=category,
                date=expense_date,
                description=description,
                amount=amount,
                payee=payee,
                is_paid=is_paid,
                paid_at=timezone.now() if is_paid else None,
                pay_method=pay_method if is_paid else '',
                pay_transaction_id=pay_txn,
                due_date=None if is_paid else today + timedelta(days=10),
            )
            ExpenseHistory.objects.create(
                expense=exp,
                at=timezone.now(),
                actor=actor,
                text='Recorded',
            )
            if is_paid:
                ExpenseHistory.objects.create(
                    expense=exp,
                    at=timezone.now(),
                    actor=actor,
                    text=f'Paid {amount} · Cash',
                )

    def _seed_sample_reservations(self, prop, admin_user):
        today = timezone.localdate()
        guests_spec = [
            ('Karim Hassan', '+8801711002233'),
            ('Nadia Rahman', '+8801811223344'),
            ('James Okafor', '+8801611998877'),
        ]
        guests = []
        for name, phone in guests_spec:
            guest, _ = Guest.objects.get_or_create(
                property=prop,
                name=name,
                defaults={'phone': phone},
            )
            guests.append(guest)

        room_pick = (
            ('401', 0, today - timedelta(days=1), today + timedelta(days=2), ReservationStatus.CHECKED_IN),
            ('410', 1, today, today + timedelta(days=3), ReservationStatus.CONFIRMED),
            ('501', 2, today + timedelta(days=2), today + timedelta(days=5), ReservationStatus.CONFIRMED),
        )
        seq = 1
        for number, guest_i, check_in, check_out, status in room_pick:
            room = Room.objects.filter(property=prop, number=number).first()
            if not room:
                continue
            code = f'SH{today.strftime("%y")}{100 + seq}'
            seq += 1
            if Reservation.objects.filter(property=prop, code=code).exists():
                continue
            rate = room.room_type.base_rate
            res = Reservation.objects.create(
                property=prop,
                code=code,
                guest=guests[guest_i],
                room_type=room.room_type,
                room=room,
                check_in=check_in,
                check_out=check_out,
                status=status,
                source=BookingSource.DIRECT,
                base_rate=rate,
                nightly_rate=rate,
                created_by=admin_user,
            )
            ReservationSegment.objects.create(
                reservation=res,
                room=room,
                from_date=check_in,
                to_date=check_out,
            )
            Folio.objects.get_or_create(reservation=res)

    def handle(self, *args, **options):
        prop, _ = Property.objects.get_or_create(
            slug='hotel-shapla',
            defaults={
                'name': 'Hotel Shapla',
                'address': 'House 22, Road 11, Gulshan 1, Dhaka 1212',
                'city': 'Dhaka',
                'owner_name': 'Farhana Kabir',
                'owner_email': 'farhana.kabir@hotelshapla.com.bd',
            },
        )
        PropertySettings.objects.get_or_create(
            property=prop,
            defaults={
                'vat_rate': Decimal('15'),
                'flash_recipients': (
                    'farhana.kabir@hotelshapla.com.bd, '
                    'imran.chowdhury@hotelshapla.com.bd'
                ),
                'flash_language': 'bn',
            },
        )

        floor_g, _ = Floor.objects.get_or_create(
            property=prop,
            code='G',
            defaults={'name': 'Ground / lobby', 'level': 0, 'sort_order': 0},
        )
        floor_4, _ = Floor.objects.get_or_create(
            property=prop,
            code='4',
            defaults={'name': '4th floor', 'level': 4, 'sort_order': 10},
        )
        floor_5, _ = Floor.objects.get_or_create(
            property=prop,
            code='5',
            defaults={'name': '5th floor', 'level': 5, 'sort_order': 20},
        )

        type_by_code = {}
        for code, name, rate, occ, is_hall in ROOM_TYPES:
            rt, _ = RoomType.objects.update_or_create(
                property=prop,
                code=code,
                defaults={
                    'name': name,
                    'base_rate': Decimal(rate),
                    'max_occupancy': occ,
                    'is_hall': is_hall,
                },
            )
            type_by_code[code] = rt

        for code, numbers in ROOM_PLAN.items():
            rt = type_by_code[code]
            for num in numbers:
                floor = floor_4 if num // 100 == 4 else floor_5
                room, created = Room.objects.get_or_create(
                    property=prop,
                    number=str(num),
                    defaults={'room_type': rt, 'floor': floor},
                )
                if created and not rt.is_hall:
                    HousekeepingState.objects.get_or_create(room=room)

        hall_rt = type_by_code['HALL']
        hall_room, created = Room.objects.get_or_create(
            property=prop,
            number='HALL',
            defaults={'room_type': hall_rt, 'floor': floor_g},
        )

        admin_user, _ = User.objects.get_or_create(
            email='farhana.kabir@hotelshapla.com.bd',
            defaults={'display_name': 'Farhana Kabir', 'is_staff': True},
        )
        if not admin_user.has_usable_password():
            admin_user.set_password('changeme')
            admin_user.save()

        self._seed_sample_reservations(prop, admin_user)
        self._seed_sample_expenses(prop, admin_user)

        PropertyMembership.objects.get_or_create(
            property=prop,
            user=admin_user,
            defaults={
                'builtin_role': BuiltinRole.ADMIN,
                'is_active': True,
                'can_book': True,
                'can_edit_reservation': True,
                'can_manage_rooms': True,
                'can_rate_override': True,
                'can_discount': True,
                'can_refund': True,
                'can_purchase_approve': True,
                'can_inv_edit': True,
                'can_reveal_id': True,
                'can_merge_guests': True,
                'can_admin': True,
                'can_guest_edit': True,
                'can_report': True,
                'can_fix': True,
                'can_spend': True,
                'can_room_board': True,
                'invite_accepted_at': timezone.now(),
            },
        )

        self.stdout.write(
            self.style.SUCCESS(
                f'Demo data ready: {prop.name} · '
                f'{Room.objects.filter(property=prop).count()} rooms · '
                f'{Reservation.objects.filter(property=prop).count()} bookings · '
                f'admin {admin_user.email} / changeme'
            )
        )