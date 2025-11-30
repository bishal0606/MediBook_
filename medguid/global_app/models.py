from django.db import models

# Create your models here.
class Department(models.Model):
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name

class Surgery(models.Model):
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='surgeries')
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name

class Implant(models.Model):
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='implants')
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name

# Indian States and Districts for location system
class IndianState(models.Model):
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=10, unique=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['name']

class IndianDistrict(models.Model):
    state = models.ForeignKey(IndianState, on_delete=models.CASCADE, related_name='districts')
    name = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.name}, {self.state.name}"

    class Meta:
        ordering = ['name']
        unique_together = ['state', 'name']
    