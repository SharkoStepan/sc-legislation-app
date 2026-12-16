# sc-legislation-app

Веб-интерфейс юридического ассистента на Flask. В разделе «Договоры»
можно подобрать документ по описанию ситуации, заполнить форму,
проверить текст и скачать его в формате DOCX.

## Запуск

1. Соберите и запустите [ostis-legislation с модулем генерации](https://github.com/SharkoStepan/ostis-legislation#documents).
   Оставьте сервер запущенным. В примерах он слушает порт `18091`.
2. В другом терминале установите зависимости приложения. Нужен Python 3.11 или 3.12.

```bash
git clone https://github.com/SharkoStepan/sc-legislation-app.git
cd sc-legislation-app
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
SC_SERVER_PORT=18091 FLASK_RUN_PORT=15000 .venv/bin/python run.py
```

3. Откройте [гостевой режим](http://localhost:15000/guest_mode) и выберите
   [«Договоры»](http://localhost:15000/templates). Для проверки введите
   «Сломались наушники, хочу вернуть деньги». Откройте претензию,
   заполните поля и нажмите «Сформировать», затем «Скачать DOCX».
   Кнопка «Выбрать самостоятельно» открывает каталог из 14 форм.

По умолчанию приложение слушает `127.0.0.1:5000`, а адрес
sc-machine берётся из `config.ini`. Для сохранения сессий между
перезапусками задайте постоянный случайный ключ в переменной окружения
`FLASK_SECRET_KEY`. Без неё приложение генерирует новый ключ при запуске.

## Как формируется документ

- В [document_forms.py](service/utils/document_forms.py) описаны поля форм,
  типы данных и проверки формата. Подбором по тексту занимается
  [document_recommendation.py](service/utils/document_recommendation.py),
  распознаванием речи — [document_speech.py](service/utils/document_speech.py).
- [Клиент OSTIS](service/agents/documents.py) передаёт тип документа и
  значения полей агентам проверки и генерации. [Шаблоны на SCs](https://github.com/SharkoStepan/ostis-legislation/tree/main/knowledge-base/document_generation)
  содержат обязательные поля, тексты и условия включения фрагментов.
- [docx_export.py](service/utils/docx_export.py) оформляет полученный текст
  в Word.

## Подбор документа по ситуации

Раздел «Договоры» сразу открывает чат. Опишите, что произошло или что вы
планируете сделать. Например, «Друг просит денег в долг». Чат предложит
договор займа и ссылку на его форму. В случае «Уже передал наличными»
чат учтёт предыдущую тему и предложит расписку. Для ситуации с просрочкой
он уточнит условия возврата и документы, подтверждающие передачу.
Для подбора по тексту используются правила и локальный поиск похожих
намерений с MiniLM. При неоднозначном вопросе чат уточняет ситуацию.
Для задач вне каталога отображается сообщение о доступных формах.

Для голосового ввода и поиска по смыслу скачайте модели. Whisper Base
распознаёт русскую речь. MiniLM сравнивает написанный или распознанный текст
с примерами задач из каталога. После установки модели работают локально.

```bash
model_dir="${XDG_DATA_HOME:-$HOME/.local/share}/ostis-documents"
mkdir -p "$model_dir/whisper-base" "$model_dir/document-intents"
for file in config.json tokenizer.json vocabulary.txt model.bin; do
  curl -fL "https://huggingface.co/Systran/faster-whisper-base/resolve/main/$file?download=true" \
    -o "$model_dir/whisper-base/$file.part" &&
    mv -- "$model_dir/whisper-base/$file.part" "$model_dir/whisper-base/$file"
done
intent_url="https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/main"
for pair in "tokenizer.json:tokenizer.json" "onnx/model_quantized.onnx:model.onnx"; do
  file="${pair#*:}"
  curl -fL "$intent_url/${pair%:*}?download=true" -o "$model_dir/document-intents/$file.part" &&
    mv -- "$model_dir/document-intents/$file.part" "$model_dir/document-intents/$file"
done
```

Для нестандартных путей задайте `DOCUMENT_WHISPER_MODEL_PATH` и
`DOCUMENT_INTENT_MODEL_PATH`. После установки перезапустите приложение.
Если смысловая модель недоступна, подбор работает по правилам.
Для резерва голосового ввода можно установить Vosk.

```bash
model_dir="${XDG_DATA_HOME:-$HOME/.local/share}/vosk"
mkdir -p "$model_dir"
model_archive=$(mktemp)
curl -fL https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip -o "$model_archive"
.venv/bin/python -m zipfile -e "$model_archive" "$model_dir"
rm -- "$model_archive"
```

Для модели в другом каталоге передайте её путь в переменной `VOSK_MODEL_PATH`.
Откройте приложение через `http://localhost:15000` или HTTPS, нажмите
на микрофон и разрешите к нему доступ. Волна показывает сигнал,
а таймер — длительность записи. Повторное нажатие останавливает запись
и отправляет распознанный текст в чат. «Отменить» удаляет запись до отправки.
Кнопка «Исправить распознанный текст» возвращает последнюю расшифровку в поле ввода.

### Каталог документов

Каталог разделён на покупки и услуги, жильё и имущество, работу, обращения
и займы. Для каждой из 14 форм доступны предпросмотр и выгрузка DOCX.

| Документ | Источник для подготовки шаблона |
|---|---|
| Претензия потребителя о недостатках товара | Закон Республики Беларусь «О защите прав потребителей», ст. 20 |
| Заявление об увольнении по желанию работника | [Трудовой кодекс, ст. 40](https://faolex.fao.org/docs/pdf/blr245118.pdf) и [образец заявления](https://decrees.by/docs/zayavlenie-na-uvolnenie-po-sobstvennomu-zhelaniyu/) |
| Заявление о выдаче справки о работе и заработной плате | [Разъяснение государственной инспекции труда по ст. 51 ТК](https://t.me/DGITBelarus/1715) |
| Расписка о получении денег в долг | [Гражданский кодекс, ст. 760–763](https://etalonline.by/document/?regnum=HK9800218) |
| Договор беспроцентного займа | [Гражданский кодекс, ст. 760–763](https://etalonline.by/document/?regnum=HK9800218) |
| Письменное обращение гражданина | [Закон № 300-З, ст. 12, в разделе обращений МНС](https://nalog.gov.by/appeal/) |
| Договор найма квартиры | [Форма по приложению 1 к постановлению Совета Министров № 1191](https://papira.by/samples/dogovor-arendy-kvartiry/template.pdf), [порядок регистрации на сайте МНС](https://nalog.gov.by/news/34578/) |
| Акт приёма-передачи квартиры | [Форма договора найма, к которому составляется акт](https://papira.by/samples/dogovor-arendy-kvartiry/template.pdf) |
| Договор купли-продажи вещи | [Гражданский кодекс, ст. 424–425 и 455](https://etalonline.by/document/?regnum=HK9800218) |
| Договор аренды вещи | [Гражданский кодекс, ст. 577–578, 585 и 593](https://etalonline.by/document/?regnum=HK9800218) |
| Договор возмездного оказания услуг | [Гражданский кодекс, ст. 733–735](https://etalonline.by/document/?regnum=HK9800218) |
| Претензия по недостаткам работы или услуги | [Закон «О защите прав потребителей», ст. 31](https://etalonline.by/document/?regnum=H10200090) |
| Заявление об обмене или возврате товара надлежащего качества | [Закон «О защите прав потребителей», ст. 28](https://etalonline.by/document/?regnum=H10200090) |
| Заявление о предоставлении трудового отпуска | [Трудовой кодекс, ст. 168](https://etalonline.by/document/?regnum=HK9900296) |

### Заполнение из описания

Запустите локальный Ollama на `127.0.0.1:11434`, загрузите модель
в Ollama и укажите её имя при запуске веб-приложения.
Интеграция использует [структурированный ответ Ollama](https://docs.ollama.com/capabilities/structured-outputs).

```bash
DOCUMENT_OLLAMA_MODEL='<имя установленной модели>' SC_SERVER_PORT=18091 FLASK_RUN_PORT=15000 .venv/bin/python run.py
```

Нажмите «Заполнить из описания» и проверьте предложенные значения.
После подтверждения сведений используйте обычную кнопку «Сформировать».

## Проверки

```bash
.venv/bin/python -m unittest -v tests.test_documents tests.test_document_recommendation
TEST_OSTIS_URL=ws://127.0.0.1:18091 .venv/bin/python -m unittest -v tests.test_documents tests.test_document_recommendation
```

Вторая команда проверяет генерацию и скачивание с подключением к sc-machine.
Для проверки подбора с установленной MiniLM добавьте перед командой `TEST_DOCUMENT_INTENTS=1`.

Для полного прогона, включая страницы приложения и локальную MiniLM, запустите
sc-machine, установите модели по инструкции выше и выполните команды из корня проекта.

```bash
.venv/bin/python -m pip install "pytest>=8.1,<9"
TEST_OSTIS_URL=ws://127.0.0.1:18091 TEST_DOCUMENT_INTENTS=1 .venv/bin/python -m pytest -q
```
