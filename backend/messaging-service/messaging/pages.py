from django.shortcuts import render


def home(request):
    return render(request, 'messaging/home.html', {'active_nav': 'messages'})
