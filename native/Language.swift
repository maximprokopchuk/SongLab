import Foundation

// Interface preferences stay separate from the audio model and project JSON.
enum AppLanguage {
    static let key = "interfaceLanguage"
    static var russian: Bool { UserDefaults.standard.string(forKey: key) == "ru" }

    // Only translate worker status and errors. Project titles, imported score
    // names, file paths and the worker protocol retain their original values.
    static func workerText(_ value: String) -> String {
        guard !russian else { return value }
        if let translated = messages[value] { return translated }
        for prefix in ["Ошибка аудиофайла: ", "YouTube не отдал аудио. Используйте MP3/WAV-файл. "] {
            if value.hasPrefix(prefix), let translated = messages[prefix] {
                return translated + String(value.dropFirst(prefix.count))
            }
        }
        let segment = "Разделение партий · фрагмент "
        if value.hasPrefix(segment) {
            return "Separating stems · segment " + String(value.dropFirst(segment.count)).replacingOccurrences(of:" из ", with:" of ")
        }
        let mix = "Сведение · "
        if value.hasPrefix(mix) { return "Mixing · " + workerText(String(value.dropFirst(mix.count))) }
        let page = "Партитура · лист "
        if value.hasPrefix(page) { return "Score · page " + String(value.dropFirst(page.count)) }
        return value
    }

    private static let messages = [
        "Вокал": "Vocals",
        "Гитара": "Guitar",
        "Бас": "Bass",
        "Ударные": "Drums",
        "Клавиши": "Piano",
        "Остальное": "Other",
        "Оригинал": "Original",
        "Ошибка аудиофайла: ": "Audio file error. ",
        "Чтение аудиофайла…": "Reading audio…",
        "Песня длиннее 30 минут. Загрузите более короткий фрагмент.": "This song exceeds 30 minutes. Use a shorter excerpt.",
        "В файле слишком мало аудио": "The file contains too little audio",
        "Определение темпа и тональности…": "Detecting tempo and key…",
        "Загрузка локальной модели Demucs (при первом запуске — скачивание)…": "Loading the local Demucs model…",
        "В записи тишина: выделить партии невозможно": "Cannot separate a silent recording",
        "Сохранение дорожек…": "Saving stems…",
        "Включите хотя бы одну дорожку и выберите непустой фрагмент": "Enable a track and select a nonempty section",
        "Сохранение минуса…": "Saving backing track…",
        "В очереди": "Queued",
        "Готово": "Ready",
        "Отменено": "Cancelled",
        "Не удалось завершить обработку": "Processing failed",
        "Неверный идентификатор проекта": "Invalid project ID",
        "Проект не найден": "Project not found",
        "Файл не найден": "File not found",
        "Неизвестная настройка": "Unknown setting",
        "Громкость должна быть от 0 до 200%": "Volume must be between 0 and 200%",
        "BPM должен быть от 20 до 400": "Tempo must be between 20 and 400 BPM",
        "Нужна HTTPS-ссылка на YouTube": "Enter a YouTube HTTPS link",
        "Некорректная ссылка": "Invalid link",
        "YouTube · новая песня": "YouTube · New song",
        "Получение доступной аудиодорожки YouTube…": "Requesting the YouTube audio track…",
        "Скачивание аудио YouTube…": "Downloading YouTube audio…",
        "Трансляции и записи длиннее 30 минут не поддерживаются": "Live streams and recordings over 30 minutes are unsupported",
        "YouTube не отдал аудио. Используйте MP3/WAV-файл. ": "YouTube audio unavailable. Use an MP3 or WAV file. ",
        "Выберите аудиофайл размером до 500 МБ": "Choose an audio file up to 500 MB",
        "First Light · демо SongLab": "First Light · SongLab demo",
        "Выберите WAV или MP3": "Choose WAV or MP3",
        "Неизвестный формат": "Unknown format",
        "Неизвестная команда": "Unknown command",
        "Неверный запрос": "Invalid request",
        "Некорректный темп или транспонирование": "Invalid speed or transposition",
        "Тональность и скорость экспортируемого минуса…": "Applying pitch and speed to the backing track…",
        "MIDI допускает 15 мелодических каналов: экспортируйте партии отдельно": "MIDI supports 15 melodic channels. Export parts individually.",
        "MusicXML слишком большой или содержит XML-сущности": "The MusicXML file is too large or contains XML entities",
        "Выберите MusicXML или MXL размером до 32 МБ": "Choose a MusicXML or MXL file up to 32 MB",
        "Некорректный контейнер MXL": "Invalid MXL container",
        "В MXL нет партитуры": "No score in the MXL file",
        "Распакованный MusicXML больше 32 МБ": "The expanded MusicXML exceeds 32 MB",
        "Это не партитура MusicXML": "This is not a MusicXML score",
        "Некорректная длительность в MusicXML": "Invalid duration in MusicXML",
        "Неподдерживаемый размер такта": "Unsupported time signature",
        "В MusicXML нет нот": "No notes in the MusicXML file",
        "Партитура слишком большая": "The score is too large",
        "Не удалось развернуть повторы MusicXML; экспортируйте развёрнутую партитуру": "Could not expand the MusicXML repeats. Export an expanded score.",
        "Слишком много повторов в партитуре": "Too many repeats in the score",
        "Чтение партий MusicXML…": "Reading MusicXML parts…",
        "MusicXML импортирован": "MusicXML imported",
        "Сначала импортируйте MusicXML": "Import MusicXML first",
        "Нужны хотя бы две точки синхронизации": "Add at least two sync points",
        "Некорректная точка синхронизации": "Invalid sync point",
        "Точки должны идти по порядку в нотах и аудио": "Sync points must increase in both the score and audio",
        "Слишком большое расхождение темпа между точками": "Tempo differs too much between points",
        "Партия не найдена": "Part not found",
        "Ноты выходят за MIDI-диапазон при таком транспонировании": "Transposed notes exceed the MIDI range",
        "Выберите MusicXML, MIDI или JSON": "Choose MusicXML, MIDI or JSON",
        "Не удалось сверстать MusicXML": "Could not lay out the score",
        "Скорость должна быть 25–200%": "Speed must be between 25% and 200%",
        "Транспонирование: −12…+12": "Transpose by up to 12 semitones",
        "Отсчёт: 0, 1 или 2 такта": "Choose a count-in of 0, 1 or 2 bars",
    ]
}

func uiText(_ english: String, _ russian: String) -> String {
    AppLanguage.russian ? russian : english
}
