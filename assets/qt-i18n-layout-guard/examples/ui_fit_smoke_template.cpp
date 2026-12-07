// Reusable Qt Widgets Offscreen UI Fit, Anti-Truncation & Round-Trip Language Audit Template
// Copy into your Qt project's test suite and wire your MainWindow + language switcher callbacks.
//
// Recommended offscreen environment before constructing QApplication:
//   qputenv("QT_QPA_PLATFORM", "offscreen");
//   qputenv("QT_SCALE_FACTOR", "1");
//   qputenv("QT_FONT_DPI", "96");

#include <QAbstractButton>
#include <QApplication>
#include <QCheckBox>
#include <QComboBox>
#include <QDir>
#include <QFontMetrics>
#include <QGroupBox>
#include <QHeaderView>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QRadioButton>
#include <QRegularExpression>
#include <QScrollBar>
#include <QSizeGrip>
#include <QStackedWidget>
#include <QStyle>
#include <QStyleOptionButton>
#include <QStyleOptionComboBox>
#include <QTabWidget>
#include <QTableWidget>
#include <QTest>
#include <QWidget>

#include <functional>
#include <iostream>

namespace QtI18nLayoutAudit {

struct AuditConfig {
    QSize viewportSize = QSize(1024, 600);  // Override for 1280x800 or desktop windows
    int minTouchHeight = 48;                // Set to 0 on desktop non-touch apps
    int minReadablePixelSize = 14;          // Set to 11 on desktop apps, or 0 to disable
    int horizontalTolerancePx = 3;
    int verticalTolerancePx = 2;
    int overlapTolerancePx = 2;
    QString screenshotDir;                  // Non-empty path to save <lang>-<page>.png
};

struct AuditReport {
    int passed = 0;
    int failed = 0;
    QStringList failureMessages;

    void record(bool ok, const QString &message) {
        if (ok) {
            ++passed;
        } else {
            ++failed;
            failureMessages.append(message);
            std::cerr << "FAIL: " << message.toStdString() << std::endl;
        }
    }
};

inline bool isMarkedDataOrSkipped(const QWidget *widget) {
    for (const QObject *node = widget; node; node = node->parent()) {
        if (node->property("_i18nData").toBool()
            || node->property("_i18nSkip").toBool()
            || node->property("_appLocalizationData").toBool()
            || node->property("_appLocalizationSkip").toBool()) {
            return true;
        }
    }
    return false;
}

inline bool isOverlayOrChrome(const QWidget *widget) {
    if (!widget) return true;
    if (widget->property("_i18nOverlay").toBool()) return true;
    if (qobject_cast<const QScrollBar *>(widget)
        || qobject_cast<const QSizeGrip *>(widget)
        || qobject_cast<const QHeaderView *>(widget)) {
        return true;
    }
    // Skip internal Qt helper widgets such as QTableWidget corner buttons or line-edit clear buttons.
    if (widget->objectName().startsWith(QStringLiteral("qt_"))) return true;
    return false;
}

inline bool containsChinese(const QString &text) {
    static const QRegularExpression re(QStringLiteral("[\\x{4E00}-\\x{9FFF}]"));
    return re.match(text).hasMatch();
}

inline void checkResidualChinese(const QString &langCode,
                                 const QString &context,
                                 const QString &text,
                                 AuditReport &report) {
    if (langCode.compare(QStringLiteral("zh"), Qt::CaseInsensitive) == 0) return;
    if (text.trimmed().isEmpty() || text.startsWith(QLatin1Char('<'))) return;
    report.record(!containsChinese(text),
                  QStringLiteral("[%1] Residual Chinese in %2: %3").arg(langCode, context, text));
}

inline void checkNoBrokenWords(const QWidget *widget,
                               const QString &text,
                               int availableWidth,
                               const QString &context,
                               const AuditConfig &cfg,
                               AuditReport &report) {
    // Split on whitespace and verify each individual Latin/Cyrillic word fits without mid-word clipping.
    static const QRegularExpression wordRe(QStringLiteral("[A-Za-z\\x{0400}-\\x{04FF}][A-Za-z0-9\\x{0400}-\\x{04FF}_-]*"));
    auto it = wordRe.globalMatch(text);
    const QFontMetrics fm = widget->fontMetrics();
    while (it.hasNext()) {
        const QString word = it.next().captured(0);
        // Ignore long technical identifiers/paths/URLs containing slashes or dots.
        if (word.size() < 4) continue;
        const int wordWidth = fm.horizontalAdvance(word);
        report.record(wordWidth <= availableWidth + cfg.horizontalTolerancePx,
                      QStringLiteral("Word wider than container (risk of mid-word truncation) in %1: word='%2' (%3px > %4px)")
                          .arg(context, word)
                          .arg(wordWidth)
                          .arg(availableWidth));
    }
}

inline void checkWidgetTextFit(QWidget *page,
                               const QString &pageName,
                               const QString &langCode,
                               const AuditConfig &cfg,
                               AuditReport &report) {
    const auto widgets = page->findChildren<QWidget *>();
    for (QWidget *w : widgets) {
        if (!w->isVisibleTo(page) || isOverlayOrChrome(w)) continue;

        const QString widgetId = pageName + QLatin1Char('/')
            + (w->objectName().isEmpty() ? QString::fromLatin1(w->metaObject()->className()) : w->objectName());

        if (cfg.minReadablePixelSize > 0
            && (qobject_cast<QAbstractButton *>(w) || qobject_cast<QLabel *>(w) || qobject_cast<QComboBox *>(w))) {
            const int px = w->font().pixelSize() > 0 ? w->font().pixelSize() : w->fontMetrics().height();
            report.record(px >= cfg.minReadablePixelSize,
                          QStringLiteral("[%1] Font too small (%2px < %3px) on %4")
                              .arg(langCode).arg(px).arg(cfg.minReadablePixelSize).arg(widgetId));
        }

        if (auto *combo = qobject_cast<QComboBox *>(w)) {
            if (!isMarkedDataOrSkipped(combo)) {
                checkResidualChinese(langCode, widgetId, combo->currentText(), report);
            }
            if (cfg.minTouchHeight > 0) {
                report.record(combo->height() >= cfg.minTouchHeight,
                              QStringLiteral("[%1] Combo touch height %2px < %3px on %4")
                                  .arg(langCode).arg(combo->height()).arg(cfg.minTouchHeight).arg(widgetId));
            }
            QStyleOptionComboBox opt;
            opt.initFrom(combo);
            opt.currentText = combo->currentText();
            const QRect editRect = combo->style()->subControlRect(
                QStyle::CC_ComboBox, &opt, QStyle::SC_ComboBoxEditField, combo);
            const int textW = combo->fontMetrics().horizontalAdvance(combo->currentText());
            report.record(textW <= editRect.width() + cfg.horizontalTolerancePx,
                          QStringLiteral("[%1] Combo text clipped before arrow on %2: '%3' (%4px > %5px)")
                              .arg(langCode, widgetId, combo->currentText())
                              .arg(textW).arg(editRect.width()));
            continue;
        }

        if (auto *table = qobject_cast<QTableWidget *>(w)) {
            for (int col = 0; col < table->columnCount(); ++col) {
                if (table->isColumnHidden(col)) continue;
                const auto *headerItem = table->horizontalHeaderItem(col);
                if (!headerItem) continue;
                const QString hText = headerItem->text();
                checkResidualChinese(langCode, widgetId + QStringLiteral("[header:%1]").arg(col), hText, report);
                if (auto *hdr = table->horizontalHeader(); hdr && hdr->isVisibleTo(page)) {
                    const int colW = hdr->sectionSize(col);
                    const QFontMetrics fm(hdr->font());
                    int maxLine = 0;
                    const QStringList lines = hText.split(QLatin1Char('\n'));
                    for (const QString &line : lines) {
                        maxLine = qMax(maxLine, fm.horizontalAdvance(line));
                    }
                    report.record(maxLine <= colW + cfg.horizontalTolerancePx,
                                  QStringLiteral("[%1] Table header clipped on %2 col %3: '%4' (%5px > %6px)")
                                      .arg(langCode, widgetId).arg(col).arg(hText).arg(maxLine).arg(colW));
                }
            }
            continue;
        }

        if (auto *tabs = qobject_cast<QTabWidget *>(w)) {
            for (int i = 0; i < tabs->count(); ++i) {
                checkResidualChinese(langCode, widgetId + QStringLiteral("[tab:%1]").arg(i), tabs->tabText(i), report);
            }
            continue;
        }

        if (auto *group = qobject_cast<QGroupBox *>(w)) {
            if (!isMarkedDataOrSkipped(group)) {
                checkResidualChinese(langCode, widgetId, group->title(), report);
            }
            continue;
        }

        QString text;
        QRect bounds = w->contentsRect();
        bool wordWrap = false;

        if (auto *btn = qobject_cast<QPushButton *>(w)) {
            text = btn->text();
            QStyleOptionButton opt;
            opt.initFrom(btn);
            opt.text = text;
            opt.icon = btn->icon();
            opt.iconSize = btn->iconSize();
            bounds = btn->style()->subElementRect(QStyle::SE_PushButtonContents, &opt, btn);
            if (!opt.icon.isNull()) {
                bounds.setWidth(bounds.width() - opt.iconSize.width() - 4);
            }
        } else if (auto *cb = qobject_cast<QCheckBox *>(w)) {
            text = cb->text();
            QStyleOptionButton opt;
            opt.initFrom(cb);
            opt.text = text;
            bounds = cb->style()->subElementRect(QStyle::SE_CheckBoxContents, &opt, cb);
        } else if (auto *rb = qobject_cast<QRadioButton *>(w)) {
            text = rb->text();
            QStyleOptionButton opt;
            opt.initFrom(rb);
            opt.text = text;
            bounds = rb->style()->subElementRect(QStyle::SE_RadioButtonContents, &opt, rb);
        } else if (auto *label = qobject_cast<QLabel *>(w)) {
            if (label->textFormat() == Qt::RichText || label->text().startsWith(QLatin1Char('<'))) continue;
            text = label->text();
            wordWrap = label->wordWrap();
            bounds.adjust(label->margin(), label->margin(), -label->margin(), -label->margin());
        } else {
            continue;
        }

        if (text.trimmed().isEmpty()) continue;

        if (!isMarkedDataOrSkipped(w)) {
            checkResidualChinese(langCode, widgetId, text, report);
        }

        const QFontMetrics fm = w->fontMetrics();
        if (wordWrap) {
            checkNoBrokenWords(w, text, bounds.width(), widgetId, cfg, report);
            const QRect needed = fm.boundingRect(
                QRect(0, 0, qMax(1, bounds.width()), 100000),
                Qt::TextWordWrap | Qt::AlignLeft,
                text);
            report.record(needed.height() <= bounds.height() + cfg.verticalTolerancePx,
                          QStringLiteral("[%1] Wrapped label vertically clipped on %2: needed %3px > %4px ('%5')")
                              .arg(langCode, widgetId).arg(needed.height()).arg(bounds.height()).arg(text));
        } else {
            const QStringList lines = text.split(QLatin1Char('\n'));
            int longest = 0;
            for (const QString &line : lines) {
                longest = qMax(longest, fm.horizontalAdvance(line));
            }
            const int totalHeight = fm.height() + (lines.size() - 1) * fm.lineSpacing();
            report.record(longest <= bounds.width() + cfg.horizontalTolerancePx,
                          QStringLiteral("[%1] Text horizontally truncated on %2: '%3' (%4px > %5px)")
                              .arg(langCode, widgetId, QString(text).replace('\n', " / "))
                              .arg(longest).arg(bounds.width()));
            report.record(totalHeight <= bounds.height() + cfg.verticalTolerancePx,
                          QStringLiteral("[%1] Text vertically truncated on %2: '%3' (%4px > %5px)")
                              .arg(langCode, widgetId, QString(text).replace('\n', " / "))
                              .arg(totalHeight).arg(bounds.height()));
        }
    }
}

inline void checkOverlapAndBounds(QWidget *page,
                                  const QString &pageName,
                                  const QString &langCode,
                                  const AuditConfig &cfg,
                                  AuditReport &report) {
    if (cfg.viewportSize.isValid()) {
        report.record(page->size().width() <= cfg.viewportSize.width()
                          && page->size().height() <= cfg.viewportSize.height(),
                      QStringLiteral("[%1] Page %2 exceeds viewport (%3x%4 > %5x%6)")
                          .arg(langCode, pageName)
                          .arg(page->width()).arg(page->height())
                          .arg(cfg.viewportSize.width()).arg(cfg.viewportSize.height()));
    }

    QList<QWidget *> containers = page->findChildren<QWidget *>();
    containers.prepend(page);
    for (QWidget *parent : containers) {
        if (!parent->isVisibleTo(page) || isOverlayOrChrome(parent)) continue;
        // Do not compare stacked children inside a QStackedWidget or QTabWidget.
        if (qobject_cast<QStackedWidget *>(parent) || qobject_cast<QTabWidget *>(parent)) continue;

        const auto directChildren = parent->findChildren<QWidget *>(QString(), Qt::FindDirectChildrenOnly);
        QList<QWidget *> visibleSiblings;
        for (QWidget *child : directChildren) {
            if (!child->isVisibleTo(page) || isOverlayOrChrome(child)) continue;
            if (child->geometry().isEmpty()) continue;
            visibleSiblings.append(child);

            const QRect pRect = parent->rect().adjusted(-1, -1, 1, 1);
            report.record(pRect.contains(child->geometry()),
                          QStringLiteral("[%1] Child %2 extends outside parent %3 on %4")
                              .arg(langCode, child->objectName(), parent->objectName(), pageName));
        }

        for (int i = 0; i < visibleSiblings.size(); ++i) {
            for (int j = i + 1; j < visibleSiblings.size(); ++j) {
                const QRect inter = visibleSiblings[i]->geometry().intersected(visibleSiblings[j]->geometry());
                const bool overlapped = inter.width() > cfg.overlapTolerancePx
                                     && inter.height() > cfg.overlapTolerancePx;
                report.record(!overlapped,
                              QStringLiteral("[%1] Sibling overlap (%2x%3px) between '%4' and '%5' on %6")
                                  .arg(langCode).arg(inter.width()).arg(inter.height())
                                  .arg(visibleSiblings[i]->objectName(), visibleSiblings[j]->objectName(), pageName));
            }
        }
    }
}

inline void auditPage(QWidget *page,
                      const QString &pageName,
                      const QString &langCode,
                      const AuditConfig &cfg,
                      AuditReport &report) {
    QCoreApplication::processEvents();
    QTest::qWait(80);
    checkWidgetTextFit(page, pageName, langCode, cfg, report);
    checkOverlapAndBounds(page, pageName, langCode, cfg, report);

    if (!cfg.screenshotDir.isEmpty()) {
        QDir().mkpath(cfg.screenshotDir);
        const QString filePath = QStringLiteral("%1/%2-%3.png").arg(cfg.screenshotDir, langCode, pageName);
        report.record(page->grab().save(filePath), QStringLiteral("Save screenshot %1").arg(filePath));
    }
}

// Execute multi-round runtime language switching audit (e.g., {"zh", "en", "zh", "en", "zh"} or {"zh", "en", "ru", "zh"}).
// - switchLanguage(langCode): switches active app language and triggers retranslation.
// - visitPages(langCode, auditCallback): activates each page in your app and invokes auditCallback(page, pageName).
// - verifyInvariants(langCode, stepIndex): asserts preserved user inputs, free data, canonical combo values,
//   dynamic labels, and zero spurious side-effect signals across every switch.
inline AuditReport runRoundTripSwitchAudit(
    const QStringList &languageSequence,
    const std::function<void(const QString &)> &switchLanguage,
    const std::function<void(const QString &, const std::function<void(QWidget *, const QString &)> &)> &visitPages,
    const std::function<void(const QString &, int, AuditReport &)> &verifyInvariants,
    const AuditConfig &cfg) {
    AuditReport report;
    for (int step = 0; step < languageSequence.size(); ++step) {
        const QString &lang = languageSequence.at(step);
        switchLanguage(lang);
        QCoreApplication::processEvents();
        QTest::qWait(160);

        verifyInvariants(lang, step, report);

        visitPages(lang, [&](QWidget *page, const QString &pageName) {
            auditPage(page, pageName, lang, cfg, report);
        });
    }
    return report;
}

}  // namespace QtI18nLayoutAudit
