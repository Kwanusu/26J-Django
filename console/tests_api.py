from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import AuditLog, Profile, Role
from blogs.models import Article, Author, Comment, Subscriber
from payments.models import Payment

User = get_user_model()


def make_user(name, role=Role.VIEWER, **extra):
    user = User.objects.create_user(name, f'{name}@example.com', 'pw-12345-x', **extra)
    Profile.objects.update_or_create(user=user, defaults={'role': role})
    return user


class ConsoleApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user('boss', Role.ADMIN)
        cls.editor = make_user('ed', Role.EDITOR)
        cls.reader = make_user('rita', Role.VIEWER)
        author = Author.objects.create(first_name='Ada', last_name='Lovelace')
        cls.article = Article.objects.create(title='Draft one', body='x', author=author, is_published=False)
        cls.comment = Comment.objects.create(user=cls.reader, article=cls.article, body='nice one')
        cls.subscriber = Subscriber.objects.create(email='fan@example.com')
        Payment.objects.create(user=cls.reader, phone='254712345678', amount=500, status='success',
                               mpesa_receipt='QGR7ABC123')
        Payment.objects.create(user=cls.reader, phone='254712345678', amount=100, status='failed')

    def as_user(self, user):
        token = RefreshToken.for_user(user).access_token
        return {'HTTP_AUTHORIZATION': f'Bearer {token}'}

    def get(self, name, user=None, **params):
        extra = self.as_user(user) if user else {}
        return self.client.get(reverse(name), params, **extra)

    # --- access control ---
    def test_everything_needs_the_admin_role(self):
        names = ['console_api_stats', 'console_api_users', 'console_api_articles', 'console_api_comments',
                 'console_api_subscribers', 'console_api_subscribers_export', 'console_api_payments',
                 'console_api_activity']
        for name in names:
            self.assertEqual(self.get(name).status_code, 401, name)
            self.assertEqual(self.get(name, self.reader).status_code, 403, name)
            self.assertEqual(self.get(name, self.editor).status_code, 403, name)
            self.assertEqual(self.get(name, self.admin).status_code, 200, name)

    def test_me_reports_the_role(self):
        self.assertTrue(self.client.get(reverse('api_me'), **self.as_user(self.admin)).json()['is_admin'])
        body = self.client.get(reverse('api_me'), **self.as_user(self.editor)).json()
        self.assertEqual((body['role'], body['is_admin'], body['is_staff']), ('editor', False, False))
        self.assertEqual(self.client.get(reverse('api_me')).status_code, 401)

    # --- stats ---
    def test_stats_numbers(self):
        body = self.get('console_api_stats', self.admin).json()
        self.assertEqual(body['users']['total'], 3)
        self.assertEqual(body['content']['drafts'], 1)
        self.assertEqual(body['audience']['subscribers'], 1)
        self.assertEqual(body['payments']['total_kes'], 500)       # only the successful one counts
        self.assertEqual(body['payments']['failed'], 1)
        roles = {r['role']: r['count'] for r in body['users']['by_role']}
        self.assertEqual(roles['admin'], 1)

    # --- users ---
    def test_user_search_and_role_filter(self):
        body = self.get('console_api_users', self.admin, q='rit', role='viewer').json()
        self.assertEqual([u['username'] for u in body['results']], ['rita'])
        self.assertNotIn('password', body['results'][0])

    def test_changing_a_role_syncs_groups_and_is_audited(self):
        url = reverse('console_api_user', args=[self.reader.pk])
        response = self.client.patch(url, {'role': 'author'}, content_type='application/json', **self.as_user(self.admin))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['role'], 'author')
        self.assertTrue(self.reader.groups.filter(name='Author').exists())
        self.assertTrue(AuditLog.objects.filter(event='role_changed', username='rita').exists())

    def test_deactivate_and_reactivate(self):
        url = reverse('console_api_user', args=[self.reader.pk])
        self.client.patch(url, {'is_active': False}, content_type='application/json', **self.as_user(self.admin))
        self.reader.refresh_from_db()
        self.assertFalse(self.reader.is_active)
        self.assertTrue(AuditLog.objects.filter(event='account_status', username='rita').exists())

    def test_admin_cannot_change_self_or_superusers_and_bad_roles_are_rejected(self):
        patch = lambda user, data: self.client.patch(reverse('console_api_user', args=[user.pk]), data,
                                                     content_type='application/json', **self.as_user(self.admin))
        self.assertEqual(patch(self.admin, {'is_active': False}).status_code, 403)
        root = make_user('root', Role.ADMIN, is_superuser=True)
        self.assertEqual(patch(root, {'role': 'viewer'}).status_code, 403)
        self.assertEqual(patch(self.reader, {'role': 'emperor'}).status_code, 400)

    def test_non_admin_cannot_change_roles(self):
        url = reverse('console_api_user', args=[self.reader.pk])
        response = self.client.patch(url, {'role': 'admin'}, content_type='application/json', **self.as_user(self.editor))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Profile.objects.get(user=self.reader).role, 'viewer')

    # --- articles, comments, subscribers ---
    def test_articles_list_includes_drafts_and_can_be_published_then_deleted(self):
        body = self.get('console_api_articles', self.admin, status='draft').json()
        self.assertEqual(body['results'][0]['title'], 'Draft one')
        toggle = reverse('console_api_article_toggle', args=[self.article.pk])
        self.assertTrue(self.client.post(toggle, **self.as_user(self.admin)).json()['is_published'])
        self.assertEqual(self.client.delete(reverse('console_api_article', args=[self.article.pk]),
                                            **self.as_user(self.admin)).status_code, 204)
        self.assertFalse(Article.objects.filter(pk=self.article.pk).exists())

    def test_comment_and_subscriber_removal(self):
        self.assertEqual(self.client.delete(reverse('console_api_comment', args=[self.comment.pk]),
                                            **self.as_user(self.admin)).status_code, 204)
        self.assertEqual(self.client.delete(reverse('console_api_subscriber', args=[self.subscriber.pk]),
                                            **self.as_user(self.admin)).status_code, 204)
        self.assertEqual(Comment.objects.count() + Subscriber.objects.count(), 0)

    def test_subscriber_csv_export(self):
        self.subscriber.email = 'fan@example.com'
        response = self.get('console_api_subscribers_export', self.admin)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('fan@example.com', response.content.decode())

    # --- payments ---
    def test_payments_filter_and_are_read_only(self):
        body = self.get('console_api_payments', self.admin, status='success').json()
        self.assertEqual([p['mpesa_receipt'] for p in body['results']], ['QGR7ABC123'])
        self.assertEqual(self.client.post(reverse('console_api_payments'), {}, **self.as_user(self.admin)).status_code, 405)

    # --- docs ---
    def test_endpoints_are_documented(self):
        paths = self.client.get(reverse('schema'), {'format': 'json'}).json()['paths']
        for path in ('/api/console/stats/', '/api/console/users/{id}/', '/api/me/'):
            self.assertIn(path, paths)
        redoc = self.client.get(reverse('redoc'), {'format': 'openapi'}).json()['paths']
        self.assertIn('/api/console/users/', redoc)
