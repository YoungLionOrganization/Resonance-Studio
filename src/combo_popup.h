#pragma once

#include <QAbstractItemView>
#include <QApplication>
#include <QComboBox>
#include <QItemDelegate>
#include <QMouseEvent>
#include <QPersistentModelIndex>
#include <QStyleOptionViewItem>
#include <QColor>
#include <QPointer>

// Keep Qt's popup, keyboard navigation and activation semantics. Paint the
// active row with the item delegate rather than relying on QSS :hover.
class ComboPopupDelegate final : public QItemDelegate
{
public:
    explicit ComboPopupDelegate(QAbstractItemView *view)
        : QItemDelegate(view), popup(view) {}

    void prepare()
    {
        hovered = QPersistentModelIndex{};
        popup->setMouseTracking(true);
        popup->viewport()->setMouseTracking(true);
        // Install after Qt's own popup filter. Never consume an event.
        popup->installEventFilter(this);
        popup->viewport()->installEventFilter(this);
        popup->viewport()->update();
    }

    void paint(QPainter *painter, const QStyleOptionViewItem &option,
               const QModelIndex &index) const override
    {
        auto opt = option;
        const bool enabled = index.flags().testFlag(Qt::ItemIsEnabled) &&
                             index.flags().testFlag(Qt::ItemIsSelectable) &&
                             opt.state.testFlag(QStyle::State_Enabled);
        const bool active = enabled && (hovered.isValid()
            ? index == hovered : opt.state.testFlag(QStyle::State_Selected));
        opt.state.setFlag(QStyle::State_Selected, active);
        opt.showDecorationSelected = true;
        if (active && !qApp->styleSheet().isEmpty()) {
            // Link is the accent role installed by Workspace::setTheme.
            const auto accent = qApp->palette().color(QPalette::Link);
            const auto text = qGray(accent.rgb()) >= 150 ? QColor("#231c12") : QColor(Qt::white);
            opt.palette.setColor(QPalette::Highlight, accent);
            opt.palette.setColor(QPalette::HighlightedText, text);
        }
        QItemDelegate::paint(painter,opt,index);
    }

    QSize sizeHint(const QStyleOptionViewItem &option, const QModelIndex &index) const override
    {
        auto size = QItemDelegate::sizeHint(option,index);
        size.setHeight(qMax(size.height()+10,30));
        size.rwidth() += 12;
        return size;
    }

protected:
    bool eventFilter(QObject *object, QEvent *event) override
    {
        if (!popup) return false;
        if (object == popup->viewport() || object == popup) {
            if (event->type() == QEvent::MouseMove && object == popup->viewport()) {
                const auto index = popup->indexAt(static_cast<QMouseEvent *>(event)->position().toPoint());
                setHovered(index.flags().testFlag(Qt::ItemIsEnabled) &&
                           index.flags().testFlag(Qt::ItemIsSelectable) ? index : QModelIndex{});
            } else if (event->type() == QEvent::Leave || event->type() == QEvent::Hide ||
                       event->type() == QEvent::KeyPress || event->type() == QEvent::Wheel) {
                setHovered({});
            }
        }
        return false;
    }

private:
    void setHovered(const QModelIndex &index)
    {
        if (hovered == index) return;
        hovered = index;
        // The native selection may have changed while moving the pointer;
        // repaint the whole small popup to avoid a stale second highlight.
        popup->viewport()->update();
    }

    QPointer<QAbstractItemView> popup;
    QPersistentModelIndex hovered;
};

class StudioComboBox final : public QComboBox
{
public:
    explicit StudioComboBox(QWidget *parent = nullptr) : QComboBox(parent)
    {
        setItemDelegate(new ComboPopupDelegate(view()));
    }

    void showPopup() override
    {
        // Some native style changes can recreate the default delegate.
        auto *delegate = dynamic_cast<ComboPopupDelegate *>(itemDelegate());
        if (!delegate) {
            delegate = new ComboPopupDelegate(view());
            setItemDelegate(delegate);
        }
        QComboBox::showPopup();
        delegate->prepare();
    }
};
