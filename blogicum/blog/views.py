from django.shortcuts import get_object_or_404, redirect
from django.views.generic import (
    CreateView,
    UpdateView,
    ListView,
    DetailView,
    DeleteView,
)
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.utils import timezone
from .forms import PostForm, CommentForm
from .models import Post, Category, Comment
from django.db.models import Count
from django.http import Http404

from django.contrib.auth.forms import UserCreationForm
from django.core.paginator import Paginator
from .forms import UserEditForm
from django.contrib.auth.models import User
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.views.decorators.http import require_http_methods


@require_http_methods(["GET", "POST"])  # разрешаем и GET, и POST
def custom_logout(request):
    """Простой выход через GET или POST"""
    # Проверяем, авторизован ли пользователь
    if request.user.is_authenticated:
        username = request.user.username
        print(f"Выход пользователя: {username}")  # для отладки

        # Выход из системы
        logout(request)

        # Полная очистка сессии
        request.session.flush()

    # Всегда перенаправляем на главную
    return redirect('blog:index')


# Регистрация пользователя
class RegistrationView(CreateView):
    form_class = UserCreationForm
    success_url = reverse_lazy("blog:index")
    template_name = "registration/registration_form.html"


# Профиль пользователя
class ProfileDetailView(DetailView):
    model = User
    template_name = "blog/profile.html"
    context_object_name = "profile"
    slug_field = "username"
    slug_url_kwarg = "username"

    def get_object(self):
        username = self.kwargs.get('username')
        return get_object_or_404(User, username=username)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.object

        # Получаем посты пользователя
        # ИСПРАВЬТЕ ЭТУ СТРОКУ: user.posts -> проверьте правильное имя связи!
        posts = user.posts.select_related("author", "category", "location") \
                          .annotate(comment_count=Count("comments")) \
                          .order_by("-pub_date")

        # Фильтр для не-владельцев
        if self.request.user != user:
            now = timezone.now()
            posts = posts.filter(is_published=True, pub_date__lte=now)

        # Пагинация
        paginator = Paginator(posts, 10)
        page_number = self.request.GET.get("page")
        page_obj = paginator.get_page(page_number)

        context["page_obj"] = page_obj
        context["is_owner"] = (
            self.request.user.is_authenticated and self.request.user == user
        )
        return context


# Редактирование профиля
class ProfileUpdateView(LoginRequiredMixin, UpdateView):
    template_name = "blog/user.html"  # ваш шаблон для редактирования
    model = User
    form_class = UserEditForm

    def get_object(self, queryset=None):
        return self.request.user

    def get_success_url(self):
        return reverse_lazy(
            "profile",  # изменили с users:profile на profile
            kwargs={"username": self.request.user.username}
        )


class CategoryPostsView(ListView):
    model = Post
    template_name = "blog/category.html"
    context_object_name = "posts"
    paginate_by = 10

    def get_queryset(self):
        self.category = get_object_or_404(
            Category, slug=self.kwargs["category_slug"], is_published=True
        )
        return (
            Post.objects.filter(
                is_published=True,
                category=self.category,
                pub_date__lte=timezone.now(),
            )
            .select_related("author")
            .annotate(comment_count=Count("comments"))
            .order_by("-pub_date")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["category"] = self.category
        return context


class PostListView(ListView):
    model = Post
    template_name = "blog/index.html"
    context_object_name = "posts"
    paginate_by = 10

    def get_queryset(self):
        return (
            Post.objects.filter(
                is_published=True,
                pub_date__lte=timezone.now(),
                category__is_published=True,
            )
            .select_related("category", "author")
            .annotate(comment_count=Count("comments"))
            .order_by("-pub_date")
        )


class PostCreateView(LoginRequiredMixin, CreateView):
    model = Post
    form_class = PostForm
    template_name = "blog/create.html"
    success_url = reverse_lazy('blog:index')  # самый простой вариант

    def form_valid(self, form):
        form.instance.author = self.request.user
        return super().form_valid(form)


class PostEditView(LoginRequiredMixin, UpdateView):
    model = Post
    form_class = PostForm
    template_name = "blog/create.html"
    pk_url_kwarg = "post_id"

    def dispatch(self, request, *args, **kwargs):
        post = self.get_object()
        if post.author != request.user:
            return redirect("blog:post_detail", post_id=post.pk)
        return super().dispatch(request, *args, **kwargs)


class PostDeleteView(LoginRequiredMixin, DeleteView):
    model = Post
    template_name = "blog/create.html"
    success_url = reverse_lazy("blog:index")
    pk_url_kwarg = "post_id"

    def dispatch(self, request, *args, **kwargs):
        post = self.get_object()
        if post.author != request.user:
            return redirect("blog:post_detail", post_id=post.pk)
        return super().dispatch(request, *args, **kwargs)


class PostDetailView(DetailView):
    model = Post
    template_name = "blog/detail.html"
    pk_url_kwarg = "post_id"

    def get_object(self, queryset=None):
        """Получить пост с проверкой доступа."""
        post = super().get_object(queryset)

        if not post.is_published and self.request.user != post.author:
            raise Http404("Пост не найден")

        if post.pub_date > timezone.now() and self.request.user != post.author:
            raise Http404("Пост не найден")

        return post

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["user"] = self.request.user
        context["form"] = CommentForm()
        context["comments"] = self.object.comments.select_related(
            "author").order_by("created_at")
        return context


class CommentCreateView(LoginRequiredMixin, CreateView):
    model = Comment
    form_class = CommentForm

    def form_valid(self, form):
        form.instance.author = self.request.user
        form.instance.post = get_object_or_404(
            Post,
            pk=self.kwargs["post_id"],
        )
        return super().form_valid(form)

    def get_success_url(self):
        context = {"post_id": self.kwargs["post_id"]}
        return reverse_lazy("blog:post_detail", kwargs=context)


class CommentUpdateView(LoginRequiredMixin, UpdateView):
    model = Comment
    form_class = CommentForm
    template_name = "blog/comment.html"

    def get_queryset(self):
        return Comment.objects.filter(author=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["comment"] = self.object
        return context

    def get_success_url(self):
        context = {"post_id": self.object.post.pk}
        return reverse_lazy(
            "blog:post_detail",
            kwargs=context,
        )


class CommentDeleteView(LoginRequiredMixin, DeleteView):
    model = Comment
    template_name = "blog/comment.html"

    def get_queryset(self):
        return Comment.objects.filter(author=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["comment"] = self.object
        context.pop("form", None)
        return context

    def get_success_url(self):
        context = {"post_id": self.object.post.pk}
        return reverse_lazy(
            "blog:post_detail",
            kwargs=context,
        )
