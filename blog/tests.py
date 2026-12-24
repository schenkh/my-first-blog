from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Post


class PostViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user('author', password='pw')
        cls.post = Post.objects.create(
            author=cls.user, title='Hello', text='World',
            published_date=timezone.now(),
        )

    def test_list_links_to_detail(self):
        response = self.client.get(reverse('post_list'))
        url = reverse('post_detail', args=[self.post.pk])
        self.assertContains(response, 'href="%s"' % url)

    def test_list_hides_unpublished_posts(self):
        Post.objects.create(author=self.user, title='Secret draft', text='x')
        self.assertNotContains(self.client.get(reverse('post_list')), 'Secret draft')

    def test_detail(self):
        response = self.client.get(reverse('post_detail', args=[self.post.pk]))
        self.assertContains(response, 'World')

    def test_detail_missing_post_is_404(self):
        response = self.client.get(reverse('post_detail', args=[9999]))
        self.assertEqual(response.status_code, 404)

    def test_new_and_edit_require_login(self):
        for url in (reverse('post_new'), reverse('post_edit', args=[self.post.pk])):
            data = {'title': 'Changed', 'text': 'x'}
            for response in (self.client.get(url), self.client.post(url, data)):
                self.assertRedirects(
                    response, '%s?next=%s' % (reverse('admin:login'), url))
        self.assertEqual(Post.objects.get().title, 'Hello')

    def test_create_post(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('post_new'), {'title': 'New', 'text': 'Body'})
        post = Post.objects.get(title='New')
        self.assertRedirects(response, reverse('post_detail', args=[post.pk]))
        self.assertEqual(post.author, self.user)

    def test_edit_post(self):
        self.client.force_login(self.user)
        url = reverse('post_edit', args=[self.post.pk])
        self.assertContains(self.client.get(url), 'Hello')
        response = self.client.post(url, {'title': 'Changed', 'text': 'World'})
        self.assertRedirects(response, reverse('post_detail', args=[self.post.pk]))
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'Changed')
