from django.shortcuts import render
from django.contrib.admin.views.decorators import staff_member_required


def home(request):
    return render(request, 'profiles/home.html', {'show_profile': True})


@staff_member_required
def moderation(request):
    return render(request, 'profiles/moderation.html', {'show_profile': True})
