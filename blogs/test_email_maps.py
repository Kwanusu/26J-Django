from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Subscriber


class EmailTests(TestCase):
    def test_subscribing_sends_welcome_email(self):
        self.client.post(reverse('subscribe'), {'email': 'new@example.com'})
        self.assertTrue(Subscriber.objects.filter(email='new@example.com').exists())
        self.assertEqual(mail.outbox[0].to, ['new@example.com'])
        self.assertEqual(mail.outbox[0].alternatives[0][1], 'text/html')   # multipart: text + HTML

    @override_settings(CONTACT_RECIPIENT='owner@example.com')
    def test_contact_form_emails_owner_and_acknowledges_visitor(self):
        response = self.client.post(reverse('contact'), {'name': 'Zed', 'email': 'zed@example.com', 'message': 'Hello <b>there</b>'})
        self.assertContains(response, 'Thank you, Zed')
        owner, ack = mail.outbox
        self.assertEqual(owner.to, ['owner@example.com'])
        self.assertEqual(owner.reply_to, ['zed@example.com'])
        self.assertEqual(ack.to, ['zed@example.com'])
        self.assertIn('&lt;b&gt;', owner.alternatives[0][0])   # HTML part is escaped

    def test_contact_form_rejects_bad_email(self):
        response = self.client.post(reverse('contact'), {'name': 'Zed', 'email': 'nope', 'message': 'Hi'})
        self.assertContains(response, 'valid email')
        self.assertEqual(mail.outbox, [])

    def test_header_injection_is_not_sent(self):
        response = self.client.post(reverse('contact'), {'name': 'Zed\nBcc: evil@example.com', 'email': 'zed@example.com', 'message': 'Hi'})
        self.assertContains(response, 'send your message right now')
        self.assertEqual(mail.outbox, [])


class MapsTests(TestCase):
    @override_settings(GOOGLE_MAPS_API_KEY='TESTKEY')
    def test_contact_page_embeds_map_when_key_set(self):
        html = self.client.get(reverse('contact')).content.decode()
        self.assertIn('id="map"', html)
        self.assertIn('TESTKEY', html)

    @override_settings(GOOGLE_MAPS_API_KEY='')
    def test_contact_page_degrades_without_key(self):
        html = self.client.get(reverse('contact')).content.decode()
        self.assertNotIn('id="map"', html)
        self.assertIn('GOOGLE_MAPS_API_KEY', html)


class SubscribeTests(TestCase):
    def test_missing_or_bad_email_is_rejected_not_a_server_error(self):
        for data in ({}, {"email": ""}, {"email": "nope"}):
            response = self.client.post(reverse('subscribe'), data)
            self.assertEqual(response.status_code, 200)
        self.assertFalse(Subscriber.objects.exists())

    def test_duplicates_are_detected_ignoring_case_and_spaces(self):
        self.client.post(reverse('subscribe'), {'email': 'Dup@Example.com'})
        response = self.client.post(reverse('subscribe'), {'email': ' dup@example.com '})
        self.assertContains(response, 'already subscribed')
        self.assertEqual(Subscriber.objects.count(), 1)


class CalorieCounterTests(TestCase):
    def test_add_remove_and_reset(self):
        from .models import Food
        for name in ('rice', 'beans'):
            self.client.post(reverse('counter'), {'name': name, 'calories': '100'})
        self.assertEqual(Food.objects.count(), 2)
        self.client.post(reverse('counter'), {'action': 'remove', 'food_id': Food.objects.first().pk})
        self.assertEqual(Food.objects.count(), 1)
        self.client.post(reverse('counter'), {'action': 'reset'})
        self.assertEqual(Food.objects.count(), 0)
