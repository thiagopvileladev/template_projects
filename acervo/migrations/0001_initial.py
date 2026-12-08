
import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Album',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('titulo', models.CharField(max_length=200, verbose_name='título')),
                ('artista', models.CharField(max_length=200)),
                ('ano_lancamento', models.PositiveSmallIntegerField(blank=True, null=True, validators=[django.core.validators.MinValueValidator(1900)], verbose_name='ano de lançamento')),
                ('capa_url', models.URLField(blank=True, verbose_name='URL da capa')),
                ('spotify_id', models.CharField(blank=True, max_length=64, null=True, unique=True, verbose_name='ID no Spotify')),
            ],
            options={
                'verbose_name': 'álbum',
                'verbose_name_plural': 'álbuns',
                'ordering': ['artista', 'titulo'],
            },
        ),
        migrations.CreateModel(
            name='Faixa',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('titulo', models.CharField(max_length=200, verbose_name='título')),
                ('duracao_ms', models.PositiveIntegerField(blank=True, null=True, verbose_name='duração (ms)')),
                ('isrc', models.CharField(blank=True, max_length=12, null=True, unique=True, validators=[django.core.validators.RegexValidator('^[A-Z]{2}[A-Z0-9]{3}\\d{7}$', 'ISRC inválido. Formato esperado: 12 caracteres, ex.: GBUM71029604.')], verbose_name='ISRC')),
                ('genero', models.CharField(choices=[('rock', 'Rock'), ('pop', 'Pop'), ('hip_hop', 'Hip-Hop / Rap'), ('eletronica', 'Eletrônica'), ('jazz', 'Jazz'), ('blues', 'Blues'), ('classica', 'Clássica'), ('mpb', 'MPB'), ('samba', 'Samba / Pagode'), ('sertanejo', 'Sertanejo'), ('funk', 'Funk'), ('rnb', 'R&B / Soul'), ('reggae', 'Reggae'), ('metal', 'Metal'), ('indie', 'Indie / Alternativo'), ('outro', 'Outro')], default='outro', max_length=20, verbose_name='gênero')),
                ('bpm', models.PositiveSmallIntegerField(blank=True, null=True, validators=[django.core.validators.MinValueValidator(20), django.core.validators.MaxValueValidator(300)], verbose_name='BPM')),
                ('popularidade', models.PositiveSmallIntegerField(blank=True, null=True, validators=[django.core.validators.MaxValueValidator(100)])),
                ('spotify_id', models.CharField(blank=True, max_length=64, null=True, unique=True, verbose_name='ID no Spotify')),
                ('album', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='faixas', to='acervo.album', verbose_name='álbum')),
            ],
            options={
                'ordering': ['album', 'titulo'],
            },
        ),
        migrations.CreateModel(
            name='Colecao',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nome', models.CharField(max_length=120)),
                ('descricao', models.CharField(blank=True, max_length=500, verbose_name='descrição')),
                ('is_publica', models.BooleanField(default=False, verbose_name='pública')),
                ('usuario', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='colecoes', to=settings.AUTH_USER_MODEL, verbose_name='usuário')),
                ('faixas', models.ManyToManyField(blank=True, related_name='colecoes', to='acervo.faixa')),
            ],
            options={
                'verbose_name': 'coleção',
                'verbose_name_plural': 'coleções',
                'ordering': ['nome'],
                'constraints': [models.UniqueConstraint(fields=('usuario', 'nome'), name='colecao_nome_unico_por_usuario')],
            },
        ),
        migrations.CreateModel(
            name='Avaliacao',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nota_pitchfork', models.FloatField(blank=True, null=True, validators=[django.core.validators.MinValueValidator(0.0), django.core.validators.MaxValueValidator(10.0)], verbose_name='nota Pitchfork')),
                ('nota_pessoal', models.FloatField(validators=[django.core.validators.MinValueValidator(0.0), django.core.validators.MaxValueValidator(10.0)], verbose_name='nota pessoal')),
                ('resenha', models.TextField(blank=True)),
                ('criado_em', models.DateTimeField(auto_now_add=True, verbose_name='criado em')),
                ('usuario', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='avaliacoes', to=settings.AUTH_USER_MODEL, verbose_name='usuário')),
                ('faixa', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='avaliacoes', to='acervo.faixa')),
            ],
            options={
                'verbose_name': 'avaliação',
                'verbose_name_plural': 'avaliações',
                'ordering': ['-criado_em'],
                'constraints': [models.UniqueConstraint(fields=('usuario', 'faixa'), name='avaliacao_unica_por_usuario'), models.CheckConstraint(condition=models.Q(('nota_pessoal__gte', 0), ('nota_pessoal__lte', 10)), name='nota_pessoal_entre_0_e_10')],
            },
        ),
    ]
