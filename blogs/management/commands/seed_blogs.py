from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta

from blogs.models import Author, Article  

TOPICS = [
    "Django REST Framework ViewSets",
    "Role-Based Access Control in APIs",
    "Pagination Strategies for Growing Apps",
    "Documenting Endpoints with Swagger",
    "Testing API Workflows in Postman",
    "Async and Await in Modern JavaScript",
    "Handling Fetch Errors and HTTP Statuses",
    "Working with JSON Files and Blobs",
    "QuerySet Optimization with select_related",
    "Preventing N+1 Queries in Django",
    "Clean Serializers and Validation Rules",
    "Managing Environments in Web Projects",
    "Debugging Frontend State and UI Bugs",
    "Structuring Scalable Django Apps",
    "Writing Maintainable Python Functions",
    "Understanding REST Status Codes",
    "Designing Predictable JSON Responses",
    "Form Validation vs API Validation",
    "Version Control Habits for Teams",
    "Automated Testing Basics for Backends",
    "Deploying Django Apps Safely",
    "Database Indexing Essentials",
    "Working with Dates and Timezones",
    "Building Accessible Web Interfaces",
    "State Management in Browser Apps",
]

ANGLES = [
    "Practical Guide",
    "Common Pitfalls and Fixes",
    "Step-by-Step Walkthrough",
    "Architecture Notes",
    "Hands-On Checklist",
]

AUTHORS_DATA = [
    {"first_name": "Grace", "last_name": "Ochieng", "email": "grace.ochieng@example.com"},
    {"first_name": "Brian", "last_name": "Mwangi", "email": "brian.mwangi@example.com"},
    {"first_name": "Amina", "last_name": "Hassan", "email": "amina.hassan@example.com"},
    {"first_name": "Kevin", "last_name": "Kiprop", "email": "kevin.kiprop@example.com"},
    {"first_name": "Faith", "last_name": "Wanjiku", "email": "faith.wanjiku@example.com"},
]


class Command(BaseCommand):
    help = "Seeds 50 distinct blog articles into the database."

    def handle(self, *args, **options):
        authors = []
        for data in AUTHORS_DATA:
            author, _ = Author.objects.get_or_create(
                email=data["email"],
                defaults={
                    "first_name": data["first_name"],
                    "last_name": data["last_name"],
                },
            )
            authors.append(author)

        today = timezone.localdate()
        created_count = 0

        for index in range(1, 51):
            topic = TOPICS[(index - 1) % len(TOPICS)]
            angle = ANGLES[(index - 1) % len(ANGLES)]
            author = authors[(index - 1) % len(authors)]

            # Keep within Article.title max_length=200
            title = f"#{index:02d} {topic}: {angle}"[:200]
            body = (
                f"Blog #{index} by {author.first_name} {author.last_name} focuses on "
                f"{topic.lower()} from a {angle.lower()} perspective.\n\n"
                f"Key takeaways for this entry: verify assumptions early, test edge cases "
                f"(such as missing records, invalid inputs, and permission boundaries), "
                f"and keep responses consistent across endpoints."
            )

            article, created = Article.objects.get_or_create(
                title=title,
                defaults={
                    "body": body,
                    "author": author,
                    "is_published": index % 7 != 0,
                },
            )

            # Because `published_on` uses `auto_now_add=True`, Django ignores it on
            # `.create()`. If you want distinct historical dates for ordering tests,
            # update `published_on` explicitly after creation:
            if created:
                target_date = today - timedelta(days=50 - index)
                Article.objects.filter(pk=article.pk).update(published_on=target_date)
                created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {created_count} new articles created (50 targeted)."
            )
        )
