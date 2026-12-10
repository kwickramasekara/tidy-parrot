/// Writes a run of spoken single digits as one number: "ticket two five one three" becomes "ticket 2513". The model
/// writes most numbers as digits itself, but digits said slowly or with little around them come out as words.
///
/// There's no model here to say which words are a number, so the rule stays narrow. Two-word runs are mostly
/// estimates ("two three weeks"), and a run beside another number ("twenty one two three", "two five one 3") is a
/// number this rule can't read, so both stay as said. Punctuation inside a run ("two, five") means the model heard
/// separate words.
enum SpokenDigits {
    static let minimumRun = 3

    static func written(_ text: String) -> String {
        let words = text.split(separator: " ", omittingEmptySubsequences: false).map(Word.init)
        var output: [String] = []
        var start = 0
        while start < words.count {
            let end = runEnd(from: start, in: words)
            if end - start >= minimumRun && !bordersAnotherNumber(start..<end, in: words) {
                let number = words[start..<end].compactMap(\.digit).map(String.init).joined()
                output.append(words[start].prefix + number + words[end - 1].suffix)
                start = end
            } else {
                // A run that fails stays whole: converting part of it would split what was said as one number.
                let next = max(end, start + 1)
                output += words[start..<next].map(\.text)
                start = next
            }
        }
        return output.joined(separator: " ")
    }

    /// The end of the run starting at `start`, or `start` if no run starts there.
    private static func runEnd(from start: Int, in words: [Word]) -> Int {
        // "Oh, one more thing": "oh" is a digit only once a run has started ("four oh one seven").
        guard words[start].digit != nil, words[start].core != "oh" else { return start }
        var last = start
        while last + 1 < words.count, touching(words[last], words[last + 1]), words[last + 1].digit != nil {
            last += 1
        }
        return last + 1
    }

    private static func bordersAnotherNumber(_ run: Range<Int>, in words: [Word]) -> Bool {
        let first = run.lowerBound
        let last = run.upperBound - 1
        let before = first > 0 && touching(words[first - 1], words[first]) && isOtherNumber(words[first - 1])
        let after = last + 1 < words.count && touching(words[last], words[last + 1]) && isOtherNumber(words[last + 1])
        return before || after
    }

    /// No punctuation between two neighbouring words.
    private static func touching(_ left: Word, _ right: Word) -> Bool {
        left.suffix.isEmpty && right.prefix.isEmpty
    }

    /// A number word that isn't a single digit, in any form ("twenty-five", "thousands"), or a number in digits.
    private static func isOtherNumber(_ word: Word) -> Bool {
        if word.core.first?.isNumber == true { return true }
        let head = String(word.core.prefix { $0 != "-" })
        return otherNumberWords.contains(head)
            || (head.hasSuffix("s") && otherNumberWords.contains(String(head.dropLast())))
    }

    private static let digits: [String: Int] = [
        "zero": 0, "oh": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
        "nine": 9,
    ]

    /// Number words that aren't single digits. "oh" is here too: before a run it's usually the exclamation.
    private static let otherNumberWords: Set<String> = [
        "oh", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
        "nineteen", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred",
        "thousand", "million", "billion", "point",
    ]

    /// One space-separated word, split into the punctuation around it and the word itself.
    private struct Word {
        let text: String
        let prefix: String
        let core: String
        let suffix: String
        var digit: Int? { SpokenDigits.digits[core] }

        init(_ text: Substring) {
            self.text = String(text)
            // Hyphens and apostrophes belong to the word: "twenty-one" and "one's" aren't digits.
            let isPunctuation = { (c: Character) in !c.isLetter && !c.isNumber && !"-'’".contains(c) }
            let prefix = text.prefix(while: isPunctuation)
            let rest = text.dropFirst(prefix.count)
            let suffix = rest.reversed().prefix(while: isPunctuation)
            self.prefix = String(prefix)
            self.suffix = String(suffix.reversed())
            core = rest.dropLast(suffix.count).lowercased()
        }
    }
}
