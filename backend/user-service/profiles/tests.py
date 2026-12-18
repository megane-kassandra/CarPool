import uuid

from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from .models import FaceAttempt, Profile

from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile

from .face_engine import FaceEngineError, MatchResult

from datetime import timedelta

from django.conf import settings
from django.utils import timezone


def token_for(user_id, account_type='INDIVIDUAL'):
    t = AccessToken()
    t['user_id'] = str(user_id)
    t['account_type'] = account_type
    return f'Bearer {t}'


class ProfileTests(APITestCase):
    def setUp(self):
        self.me = uuid.uuid4()
        self.other = uuid.uuid4()
        self.as_user(self.me)

    def as_user(self, uid, account_type='INDIVIDUAL'):
        self.client.credentials(HTTP_AUTHORIZATION=token_for(uid, account_type))

    # --- mon profil ---
    def test_requires_login(self):
        self.client.credentials()
        self.assertEqual(self.client.get('/api/v1/users/me/').status_code, 401)

    def test_first_visit_creates_empty_profile(self):
        r = self.client.get('/api/v1/users/me/')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['user_id'], str(self.me))
        self.assertEqual(r.data['display_name'], 'Utilisateur CarPool')
        self.assertEqual(r.data['verification_status'], 'PENDING')
        self.assertFalse(r.data['has_photo'])
        self.assertEqual(Profile.objects.count(), 1)

    def test_second_visit_does_not_create_another(self):
        self.client.get('/api/v1/users/me/')
        self.client.get('/api/v1/users/me/')
        self.assertEqual(Profile.objects.count(), 1)

    def test_account_type_comes_from_token(self):
        self.as_user(self.me, 'DRIVER')
        r = self.client.get('/api/v1/users/me/')
        self.assertEqual(r.data['account_type'], 'DRIVER')

    def test_update_profile(self):
        r = self.client.patch('/api/v1/users/me/', {
            'first_name': 'Awa', 'last_name': 'Ngono', 'city': 'Yaoundé', 'bio': 'Je voyage souvent.',
        }, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['display_name'], 'Awa Ngono')
        profile = Profile.objects.get(user_id=self.me)
        self.assertEqual(profile.city, 'Yaoundé')
        self.assertEqual(profile.first_name, 'Awa')
        self.assertEqual(profile.last_name, 'Ngono')
        self.assertEqual(profile.bio, 'Je voyage souvent.')

    def test_cannot_set_protected_fields(self):
        """Personne ne peut se déclarer vérifié, se donner une note ou changer d'identifiant."""
        self.client.get('/api/v1/users/me/')
        r = self.client.patch('/api/v1/users/me/', {
            'verification_status': 'VERIFIED',
            'face_login_enabled': True,
            'rating_count': 100,
            'account_type': 'DRIVER',
            'user_id': str(self.other),
        }, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        p = Profile.objects.get(user_id=self.me)
        self.assertEqual(p.verification_status, 'PENDING')
        self.assertFalse(p.face_login_enabled)
        self.assertEqual(p.rating_count, 0)
        self.assertEqual(p.account_type, 'INDIVIDUAL')
        self.assertFalse(Profile.objects.filter(user_id=self.other).exists())

    def test_bio_too_long_refused(self):
        r = self.client.patch('/api/v1/users/me/', {'bio': 'x' * 501}, format='json')
        self.assertEqual(r.status_code, 400)

    # --- le profil d'un autre ---
    def test_view_other_profile(self):
        Profile.objects.create(user_id=self.other, first_name='Paul', last_name='Biya',
                               rating_sum=9, rating_count=2)
        r = self.client.get(f'/api/v1/users/{self.other}/')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['display_name'], 'Paul Biya')
        self.assertEqual(r.data['rating_average'], 4.5)

    def test_other_profile_hides_private_fields(self):
        Profile.objects.create(user_id=self.other, verification_status='VERIFIED',
                               face_login_enabled=True)
        r = self.client.get(f'/api/v1/users/{self.other}/')
        for hidden in ('verification_status', 'face_login_enabled', 'has_photo', 'account_type'):
            self.assertNotIn(hidden, r.data)

    def test_unknown_profile_is_404(self):
        self.assertEqual(self.client.get(f'/api/v1/users/{uuid.uuid4()}/').status_code, 404)

    def test_other_profile_requires_login(self):
        Profile.objects.create(user_id=self.other)
        self.client.credentials()
        self.assertEqual(self.client.get(f'/api/v1/users/{self.other}/').status_code, 401)

    def test_no_rating_means_none(self):
        Profile.objects.create(user_id=self.other)
        r = self.client.get(f'/api/v1/users/{self.other}/')
        self.assertIsNone(r.data['rating_average'])
        
        
def img(content, name='x.jpg', content_type='image/jpeg'):
    return SimpleUploadedFile(name, content, content_type=content_type)


class PhotoTests(APITestCase):
    URL = '/api/v1/users/me/photo/'

    def setUp(self):
        self.me = uuid.uuid4()
        self.client.credentials(HTTP_AUTHORIZATION=token_for(self.me))

    def upload(self, photo=b'FACE:alice', document=b'FACE:alice'):
        data = {}
        if photo is not None:
            data['photo'] = img(photo)
        if document is not None:
            data['document'] = img(document)
        return self.client.put(self.URL, data, format='multipart')

    def profile(self):
        return Profile.objects.get(user_id=self.me)

    def test_requires_login(self):
        self.client.credentials()
        self.assertEqual(self.upload().status_code, 401)

    def test_matching_document_verifies_profile(self):
        r = self.upload()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data, {'verification_status': 'VERIFIED'})
        self.assertTrue(self.profile().is_verified)
        self.assertIsNotNone(self.profile().verified_at)
        self.assertEqual(bytes(self.profile().identity_document), b'FACE:alice')

    def test_response_never_contains_score(self):
        r = self.upload()
        self.assertNotIn('similarity', r.data)
        self.assertNotIn('verification_score', r.data)

    def test_owner_can_read_own_photo(self):
        self.upload()
        r = self.client.get(self.URL)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b'FACE:alice')
        self.assertEqual(r['Content-Type'], 'image/jpeg')
        self.assertIn('no-store', r['Cache-Control'])

    def test_owner_can_read_own_identity_document(self):
        self.upload()
        r = self.client.get('/api/v1/users/me/identity-document/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b'FACE:alice')
        self.assertIn('no-store', r['Cache-Control'])

    def test_no_photo_is_404(self):
        self.assertEqual(self.client.get(self.URL).status_code, 404)

    def test_requires_login_to_read(self):
        self.client.credentials()
        self.assertEqual(self.client.get(self.URL).status_code, 401)

    def test_photo_with_multiple_faces_fails_required_comparison(self):
        r = self.upload(photo=b'FACE:alice+bob')
        self.assertEqual(r.status_code, 422)
        self.assertFalse(Profile.objects.filter(user_id=self.me).exists())

    def test_photo_mismatch_fails_required_comparison(self):
        r = self.upload(photo=b'FACE:flou')
        self.assertEqual(r.status_code, 422)
        self.assertFalse(Profile.objects.filter(user_id=self.me).exists())

    def test_photo_without_face_fails_required_comparison(self):
        r = self.upload(photo=b'un paysage')
        self.assertEqual(r.status_code, 422)
        self.assertFalse(Profile.objects.filter(user_id=self.me).exists())

    def test_document_without_face_fails_required_comparison(self):
        r = self.upload(document=b'un papier vide')
        self.assertEqual(r.status_code, 422)
        self.assertFalse(Profile.objects.filter(user_id=self.me).exists())

    def test_other_person_document_must_not_be_saved(self):
        r = self.upload(photo=b'FACE:alice', document=b'FACE:bob')
        self.assertEqual(r.status_code, 422)
        self.assertFalse(Profile.objects.filter(user_id=self.me).exists())

    def test_missing_document_is_required(self):
        r = self.upload(document=None)
        self.assertEqual(r.status_code, 400)

    def test_missing_photo_refused(self):
        self.assertEqual(self.upload(photo=None).status_code, 400)

    def test_wrong_format_refused(self):
        r = self.client.put(self.URL, {
            'photo': img(b'FACE:alice', 'x.gif', 'image/gif'),
            'document': img(b'FACE:alice'),
        }, format='multipart')
        self.assertEqual(r.status_code, 400)

    def test_image_over_ten_megabytes_refused(self):
        r = self.client.put(self.URL, {
            'photo': img(b'FACE:alice' + b'0' * (11 * 1024 * 1024)),
            'document': img(b'FACE:alice'),
        }, format='multipart')
        self.assertEqual(r.status_code, 400)

    # --- remplacement ---
    def test_replacement_with_matching_document(self):
        self.upload(photo=b'FACE:alice', document=b'FACE:alice')
        r = self.upload(photo=b'FACE:alice', document=b'FACE:alice')
        self.assertEqual(r.status_code, 200)

    def test_replacement_by_another_face_does_not_overwrite_verified_images(self):
        self.upload(photo=b'FACE:alice', document=b'FACE:alice')
        r = self.upload(photo=b'FACE:bob', document=b'FACE:alice')
        self.assertEqual(r.status_code, 422)
        p = self.profile()
        self.assertEqual(bytes(p.photo), b'FACE:alice')
        self.assertEqual(bytes(p.identity_document), b'FACE:alice')
        self.assertEqual(p.verification_status, 'VERIFIED')

    def test_mismatch_is_compared_and_rejected(self):
        with patch('profiles.face_engine.FakeFaceEngine.compare',
                   return_value=MatchResult(False, 70.0)) as compare:
            r = self.upload(photo=b'FACE:alice', document=b'FACE:alice')
        compare.assert_called_once()
        self.assertEqual(r.status_code, 422, r.data)
        self.assertFalse(Profile.objects.filter(user_id=self.me).exists())

    def test_doubtful_replacement_keeps_previous_verified_pair(self):
        self.upload(photo=b'FACE:alice', document=b'FACE:alice')
        with patch('profiles.face_engine.FakeFaceEngine.compare',
                   return_value=MatchResult(False, 70.0)):
            r = self.upload(photo=b'FACE:bob', document=b'FACE:alice')
        self.assertEqual(r.status_code, 422)
        self.assertEqual(bytes(self.profile().photo), b'FACE:alice')
        self.assertEqual(bytes(self.profile().identity_document), b'FACE:alice')
        self.assertEqual(self.profile().verification_status, 'VERIFIED')

    def test_engine_down_blocks_required_comparison(self):
        with patch('profiles.face_engine.FakeFaceEngine.compare',
                   side_effect=FaceEngineError('réseau')):
            r = self.upload()
        self.assertEqual(r.status_code, 503)
        self.assertFalse(Profile.objects.filter(user_id=self.me).exists())

    def test_has_photo_flag_on_my_profile(self):
        self.upload()
        profile = self.client.get('/api/v1/users/me/').data
        self.assertTrue(profile['has_photo'])
        self.assertTrue(profile['has_identity_document'])
        
        
class FaceLoginSettingTests(APITestCase):
    URL = '/api/v1/users/me/face-login/'

    def setUp(self):
        self.me = uuid.uuid4()
        self.client.credentials(HTTP_AUTHORIZATION=token_for(self.me))

    def verified_profile(self):
        return Profile.objects.create(
            user_id=self.me, photo=b'FACE:alice', photo_content_type='image/jpeg',
            verification_status='VERIFIED')

    def enable(self, **extra):
        return self.client.put(self.URL, {'enabled': True, 'consent': True, **extra}, format='json')

    def test_requires_login(self):
        self.client.credentials()
        self.assertEqual(self.enable().status_code, 401)

    def test_enable_without_consent_refused(self):
        self.verified_profile()
        r = self.client.put(self.URL, {'enabled': True}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Profile.objects.get(user_id=self.me).face_login_enabled)

    def test_enable_without_photo_refused(self):
        self.assertEqual(self.enable().status_code, 409)

    def test_enable_with_unverified_photo_is_allowed_with_consent(self):
        Profile.objects.create(user_id=self.me, photo=b'FACE:alice', verification_status='REVIEW')
        self.assertEqual(self.enable().status_code, 200)

    def test_enable_records_consent(self):
        self.verified_profile()
        r = self.enable()
        self.assertEqual(r.status_code, 200, r.data)
        p = Profile.objects.get(user_id=self.me)
        self.assertTrue(p.face_login_enabled)
        self.assertIsNotNone(p.face_consent_at)
        self.assertTrue(self.client.get('/api/v1/users/me/').data['face_login_enabled'])

    def test_disable_keeps_photo(self):
        self.verified_profile()
        self.enable()
        r = self.client.put(self.URL, {'enabled': False}, format='json')
        self.assertEqual(r.status_code, 200)
        p = Profile.objects.get(user_id=self.me)
        self.assertFalse(p.face_login_enabled)
        self.assertIsNone(p.face_consent_at)
        self.assertTrue(p.photo)

    def test_disable_without_profile_is_fine(self):
        r = self.client.put(self.URL, {'enabled': False}, format='json')
        self.assertEqual(r.status_code, 200)


class InternalFaceVerifyTests(APITestCase):
    def setUp(self):
        self.user = uuid.uuid4()
        self.url = f'/internal/users/{self.user}/face-verify/'
        self.key = {'HTTP_X_INTERNAL_KEY': settings.INTERNAL_API_KEY}
        Profile.objects.create(
            user_id=self.user, photo=b'FACE:alice', photo_content_type='image/jpeg',
            verification_status='VERIFIED', face_login_enabled=True)

    def verify(self, capture=b'FACE:alice', headers=None, url=None):
        headers = self.key if headers is None else headers
        return self.client.post(url or self.url, {'capture': img(capture)},
                                format='multipart', **headers)

    # --- accès ---
    def test_requires_internal_key(self):
        self.assertEqual(self.verify(headers={}).status_code, 403)

    def test_wrong_key_refused(self):
        self.assertEqual(self.verify(headers={'HTTP_X_INTERNAL_KEY': 'faux'}).status_code, 403)

    def test_user_token_is_not_enough(self):
        headers = {'HTTP_AUTHORIZATION': token_for(self.user)}
        self.assertEqual(self.verify(headers=headers).status_code, 403)

    # --- comparaison ---
    def test_same_face_matches(self):
        r = self.verify()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data, {'match': True, 'reason': ''})

    def test_other_face_does_not_match(self):
        r = self.verify(capture=b'FACE:bob')
        self.assertEqual(r.data, {'match': False, 'reason': 'no_match'})
        self.assertEqual(FaceAttempt.objects.filter(user_id=self.user, success=False).count(), 1)

    def test_response_never_contains_score(self):
        r = self.verify()
        self.assertEqual(set(r.data), {'match', 'reason'})

    def test_capture_without_face_is_not_a_failure(self):
        r = self.verify(capture=b'un mur')
        self.assertEqual(r.data['reason'], 'no_face')
        self.assertEqual(FaceAttempt.objects.count(), 0)

    # --- conditions ---
    def test_disabled_option(self):
        Profile.objects.filter(user_id=self.user).update(face_login_enabled=False)
        self.assertEqual(self.verify().data, {'match': False, 'reason': 'not_enabled'})

    def test_unverified_photo_can_be_used_when_face_login_is_enabled(self):
        Profile.objects.filter(user_id=self.user).update(verification_status='REVIEW')
        self.assertTrue(self.verify().data['match'])

    def test_unknown_user_looks_like_disabled(self):
        r = self.verify(url=f'/internal/users/{uuid.uuid4()}/face-verify/')
        self.assertEqual(r.data, {'match': False, 'reason': 'not_enabled'})

    def test_wrong_format_refused(self):
        r = self.client.post(self.url, {'capture': img(b'FACE:alice', 'x.gif', 'image/gif')},
                             format='multipart', **self.key)
        self.assertEqual(r.status_code, 400)

    def test_engine_down_returns_503(self):
        with patch('profiles.face_engine.FakeFaceEngine.compare',
                   side_effect=FaceEngineError('réseau')):
            r = self.verify()
        self.assertEqual(r.status_code, 503)

    # --- verrouillage ---
    def fail_times(self, n):
        for _ in range(n):
            self.verify(capture=b'FACE:bob')

    def test_locked_after_five_failures(self):
        self.fail_times(5)
        r = self.verify(capture=b'FACE:alice')   # même le bon visage est refusé
        self.assertEqual(r.data, {'match': False, 'reason': 'locked'})

    def test_four_failures_do_not_lock(self):
        self.fail_times(4)
        self.assertTrue(self.verify().data['match'])

    def test_success_resets_the_count(self):
        self.fail_times(4)
        self.verify()                              # succès
        self.fail_times(4)
        self.assertTrue(self.verify().data['match'])

    def test_lock_expires_after_fifteen_minutes(self):
        self.fail_times(5)
        FaceAttempt.objects.update(created_at=timezone.now() - timedelta(minutes=16))
        self.assertTrue(self.verify().data['match'])

    def test_lock_does_not_affect_other_users(self):
        self.fail_times(5)
        other = uuid.uuid4()
        Profile.objects.create(user_id=other, photo=b'FACE:carl', photo_content_type='image/jpeg',
                               verification_status='VERIFIED', face_login_enabled=True)
        r = self.verify(capture=b'FACE:carl', url=f'/internal/users/{other}/face-verify/')
        self.assertTrue(r.data['match'])
        

class InternalCardTests(APITestCase):
    def setUp(self):
        self.user = uuid.uuid4()
        self.key = {'HTTP_X_INTERNAL_KEY': settings.INTERNAL_API_KEY}
        Profile.objects.create(
            user_id=self.user, first_name='Paul', last_name='Biya', city='Douala',
            rating_sum=9, rating_count=2, photo=b'FACE:paul', photo_content_type='image/png',
            verification_status='VERIFIED', face_login_enabled=True, account_type='DRIVER')

    def card(self, user=None, **headers):
        headers = headers or self.key
        return self.client.get(f'/internal/users/{user or self.user}/card/', **headers)

    def photo(self, user=None, **headers):
        headers = headers or self.key
        return self.client.get(f'/internal/users/{user or self.user}/photo/', **headers)

    # --- carte ---
    def test_card_requires_internal_key(self):
        self.assertEqual(self.client.get(f'/internal/users/{self.user}/card/').status_code, 403)

    def test_user_token_is_not_enough_for_card(self):
        r = self.card(HTTP_AUTHORIZATION=token_for(self.user))
        self.assertEqual(r.status_code, 403)

    def test_card_content(self):
        r = self.card()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['display_name'], 'Paul Biya')
        self.assertEqual(r.data['city'], 'Douala')
        self.assertEqual(r.data['rating_average'], 4.5)
        self.assertTrue(r.data['has_photo'])

    def test_card_hides_private_fields(self):
        r = self.card()
        for hidden in ('verification_status', 'face_login_enabled', 'account_type', 'photo'):
            self.assertNotIn(hidden, r.data)

    def test_card_announces_photo_even_when_identity_is_unverified(self):
        Profile.objects.filter(user_id=self.user).update(verification_status='REVIEW')
        self.assertTrue(self.card().data['has_photo'])

    def test_card_unknown_user(self):
        self.assertEqual(self.card(user=uuid.uuid4()).status_code, 404)

    # --- photo ---
    def test_photo_requires_internal_key(self):
        self.assertEqual(self.client.get(f'/internal/users/{self.user}/photo/').status_code, 403)

    def test_user_token_is_not_enough_for_photo(self):
        r = self.photo(HTTP_AUTHORIZATION=token_for(self.user))
        self.assertEqual(r.status_code, 403)

    def test_photo_is_served(self):
        r = self.photo()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b'FACE:paul')
        self.assertEqual(r['Content-Type'], 'image/png')
        self.assertIn('no-store', r['Cache-Control'])

    def test_unverified_photo_is_served_for_authorized_trip_participants(self):
        Profile.objects.filter(user_id=self.user).update(verification_status='REVIEW')
        self.assertEqual(self.photo().status_code, 200)

    def test_no_photo(self):
        other = uuid.uuid4()
        Profile.objects.create(user_id=other)
        self.assertEqual(self.photo(user=other).status_code, 404)

    def test_photo_unknown_user(self):
        self.assertEqual(self.photo(user=uuid.uuid4()).status_code, 404)
