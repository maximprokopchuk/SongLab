import Foundation

@main struct LanguageTests {
    static func main() {
        let defaults = UserDefaults.standard
        let saved = defaults.string(forKey: AppLanguage.key)
        defer { defaults.set(saved, forKey: AppLanguage.key) }
        defaults.removeObject(forKey: AppLanguage.key)
        precondition(uiText("Play", "Играть") == "Play")
        precondition(AppLanguage.workerText("Сведение · Гитара") == "Mixing · Guitar")
        precondition(AppLanguage.workerText("Разделение партий · фрагмент 1 из 5") == "Separating stems · segment 1 of 5")
        precondition(AppLanguage.workerText("Unknown") == "Unknown")
        defaults.set("ru", forKey: AppLanguage.key)
        precondition(uiText("Play", "Играть") == "Играть")
        precondition(AppLanguage.workerText("Сведение · Гитара") == "Сведение · Гитара")
        defaults.set("en", forKey: AppLanguage.key)
        precondition(AppLanguage.workerText("Чтение партий MusicXML…") == "Reading MusicXML parts…")
    }
}
