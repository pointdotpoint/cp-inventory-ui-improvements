// Wardrobe UI Improvements: repairs the inventory after a quick wardrobe close.
//
// Equipment-EX opens its wardrobe inside the inventory with ShowWardrobeScreen, which plays the
// inventory's default_wrapper_outro and drops the animation handle; HideWardrobeScreen plays
// default_wrapper_Intro without stopping it (vanilla's StartModeTransitionAnimation calls
// GotoEndAndStop on the outro first). Opening the wardrobe stalls the game, so a close right after
// the opening lands while the outro still runs, the outro ends last, and the inventory's panels
// (the RELATED links with the WARDROBE button above all) stay faded out and unclickable until the
// inventory is rebuilt. Reproduced in game in 1.0.4 with a click then Esc 0.3 s later, and with
// A then B on a pad.
//
// Equipment-EX's own methods cannot be wrapped (they are script-defined), but vanilla's OnBack,
// which it wraps to close the wardrobe, can. After a close, once the animations are over, every
// panel still below the opacity the Intro ends at gets that opacity and the Intro's end position
// written directly. The Intro is never played again: it starts by blanking every panel, which
// flickered up to three times (Nexus bug 1201568: a mod that keeps Equipment-EX from hiding the
// divider and the small text under RELATED, whose Intro ends at 0.1). A wardrobe widget left behind
// while Equipment-EX counts it as closed (its fade-out never finished) is removed, since
// ShowWardrobeScreen refuses to open while one exists.

@addField(gameuiInventoryGameController)
private let m_wtCloseCheck: ref<inkAnimProxy>;

@addField(gameuiInventoryGameController)
private let m_wtCloseChecks: Int32;

@addField(gameuiInventoryGameController)
private let m_wtCloseLooks: Int32;

@addField(gameuiInventoryGameController)
private let m_wtListCheck: ref<inkAnimProxy>;

@addField(gameuiInventoryGameController)
private let m_wtListWaited: Bool;

@addField(gameuiInventoryGameController)
private let m_wtIntroPanels: array<ref<WardrobeTabsIntroPanel>>;

@wrapMethod(gameuiInventoryGameController)
protected cb func OnBack(userData: ref<IScriptable>) -> Bool {
    let wasOpen: Bool = this.m_wardrobeReady && IsDefined(this.GetChildWidgetByPath(n"wardrobe"));
    let result: Bool = wrappedMethod(userData);
    if wasOpen && !this.m_wardrobeReady {
        this.m_wtCloseChecks = 0;
        this.WardrobeTabsStartCloseCheck();
        this.m_wtListWaited = false;
        this.WardrobeTabsScheduleListCheck(WardrobeTabsListDelay());
    }
    return result;
}

@wrapMethod(gameuiInventoryGameController)
protected cb func OnUninitialize() -> Bool {
    if IsDefined(this.m_wtCloseCheck) {
        this.m_wtCloseCheck.Stop();
        this.m_wtCloseCheck = null;
    }
    if IsDefined(this.m_wtListCheck) {
        this.m_wtListCheck.Stop();
        this.m_wtListCheck = null;
    }
    return wrappedMethod();
}

// The first look comes when the Intro is over (its last track ends 0.83 s after the close), the
// next ones 0.2 s apart: longer than any moment in which the Intro or the outro moves no panel
// (0.11 s), so two equal looks mean that neither is running. tools/tests/test_intro_panels.py
// checks these numbers and the table below against the game's animation file.
public func WardrobeTabsFirstLookDelay() -> Float = 0.85;
public func WardrobeTabsNextLookDelay() -> Float = 0.2;

@addMethod(gameuiInventoryGameController)
private func WardrobeTabsStartCloseCheck() -> Void {
    this.m_wtCloseLooks = 0;
    this.m_wtIntroPanels = WardrobeTabsIntroPanels();
    this.WardrobeTabsScheduleCloseCheck(WardrobeTabsFirstLookDelay());
}

// A timer on the inventory's clock: an animation that changes nothing.
public func WardrobeTabsTimer(delay: Float) -> ref<inkAnimDef> {
    let interpolator: ref<inkAnimTransparency> = new inkAnimTransparency();
    interpolator.SetDuration(delay);
    interpolator.SetStartTransparency(1.0);
    interpolator.SetEndTransparency(1.0);
    let definition: ref<inkAnimDef> = new inkAnimDef();
    definition.AddInterpolator(interpolator);
    return definition;
}

@addMethod(gameuiInventoryGameController)
private func WardrobeTabsScheduleCloseCheck(delay: Float) -> Void {
    if IsDefined(this.m_wtCloseCheck) {
        this.m_wtCloseCheck.Stop();
    }
    this.m_wtCloseCheck = this.GetRootWidget().PlayAnimation(WardrobeTabsTimer(delay));
    this.m_wtCloseCheck.RegisterToCallback(inkanimEventType.OnFinish, this, n"OnWardrobeTabsCloseCheck");
}

@addMethod(gameuiInventoryGameController)
protected cb func OnWardrobeTabsCloseCheck(anim: ref<inkAnimProxy>) -> Bool {
    this.m_wtCloseCheck = null;
    // Reopened in the meantime, or another inventory mode: nothing to repair.
    if this.m_wardrobeReady || NotEquals(this.m_mode, InventoryModes.Default) {
        return false;
    }
    let root: ref<inkCompoundWidget> = this.GetRootCompoundWidget();
    let moving: Bool = WardrobeTabsLookAtIntroPanels(root, this.m_wtIntroPanels);
    this.m_wtCloseLooks += 1;
    if this.m_wtCloseLooks == 2 {
        this.WardrobeTabsRepairClosedWardrobe();
    }
    // The first look, or something still moves the panels: look again. After 2 s of that, write
    // only the panels that stood still themselves.
    if moving && this.m_wtCloseLooks < 12 {
        this.WardrobeTabsScheduleCloseCheck(WardrobeTabsNextLookDelay());
        return true;
    }
    let written: String = WardrobeTabsPutBackIntroPanels(root, this.m_wtIntroPanels);
    if NotEquals(written, "") {
        this.m_wtCloseChecks += 1;
        ModLog(n"WardrobeTabs", "Quick wardrobe close: panels left faded, put back (" + ToString(this.m_wtCloseChecks) + "):" + written);
        // Look once more later; give up after three tries.
        if this.m_wtCloseChecks < 3 {
            this.WardrobeTabsStartCloseCheck();
        }
    }
    return true;
}

// The RELATED list ("1.9") is the one panel the outro fades later (until 0.486 s) than the Intro
// brings it back (0.061 s), so a wardrobe closed while the outro still runs loses the list alone.
// It is put back here, while its buttons still fade in; at the check above it would pop in after
// everything else. The outro starts before the close, so it is over 0.5 s after it. The timer may
// end in the very frame of the outro's last write, so the list is written a frame later.
public func WardrobeTabsListDelay() -> Float = 0.5;
public func WardrobeTabsListNextFrame() -> Float = 0.01;

@addMethod(gameuiInventoryGameController)
private func WardrobeTabsScheduleListCheck(delay: Float) -> Void {
    if IsDefined(this.m_wtListCheck) {
        this.m_wtListCheck.Stop();
    }
    this.m_wtListCheck = this.GetRootWidget().PlayAnimation(WardrobeTabsTimer(delay));
    this.m_wtListCheck.RegisterToCallback(inkanimEventType.OnFinish, this, n"OnWardrobeTabsListCheck");
}

@addMethod(gameuiInventoryGameController)
protected cb func OnWardrobeTabsListCheck(anim: ref<inkAnimProxy>) -> Bool {
    this.m_wtListCheck = null;
    if this.m_wardrobeReady || NotEquals(this.m_mode, InventoryModes.Default) {
        return false;
    }
    if !this.m_wtListWaited {
        this.m_wtListWaited = true;
        this.WardrobeTabsScheduleListCheck(WardrobeTabsListNextFrame());
        return true;
    }
    let list: ref<inkWidget> = WardrobeTabsWidgetAt(this.GetRootCompoundWidget(), "1.9");
    if IsDefined(list) && list.GetOpacity() < 0.99 {
        list.SetOpacity(1.0);
        list.SetVisible(true);
        ModLog(n"WardrobeTabs", "Quick wardrobe close: RELATED list left faded, put back early");
    }
    return true;
}

@addMethod(gameuiInventoryGameController)
private func WardrobeTabsRepairClosedWardrobe() -> Void {
    if IsDefined(this.GetChildWidgetByPath(n"wardrobe")) {
        this.GetRootCompoundWidget().RemoveChildByName(n"wardrobe");
        ModLog(n"WardrobeTabs", "Quick wardrobe close: removed a wardrobe left behind");
    }
    // Equipment-EX hides the paperdoll when its slide to the wardrobe's place ends
    // (OnPaperDollSlideComplete), even if the wardrobe has closed by then.
    if !inkWidgetRef.IsVisible(this.m_paperDollWidget) {
        inkWidgetRef.SetVisible(this.m_paperDollWidget, true);
        ModLog(n"WardrobeTabs", "Quick wardrobe close: paperdoll left hidden; shown again");
    }
}

// A widget default_wrapper_Intro fades in.
public class WardrobeTabsIntroPanel extends IScriptable {
    public let path: String;      // index path from the root
    public let opacity: Float;    // what the Intro ends at
    public let slides: Bool;      // the Intro also slides it to 0, 0 (the outro slid it away)
    public let looked: Bool;
    public let still: Bool;       // the same at the last two looks
    public let seen: Float;
    public let seenAt: Vector2;

    public static func Make(path: String, opacity: Float, slides: Bool) -> ref<WardrobeTabsIntroPanel> {
        let panel: ref<WardrobeTabsIntroPanel> = new WardrobeTabsIntroPanel();
        panel.path = path;
        panel.opacity = opacity;
        panel.slides = slides;
        return panel;
    }
}

// From inventory_screen_animations.inkanim, in the file's order. Left out: [0], which the Intro
// keeps at 0, [4], which only scales, and the file's six tracks without a target.
public func WardrobeTabsIntroPanels() -> array<ref<WardrobeTabsIntroPanel>> {
    let panels: array<ref<WardrobeTabsIntroPanel>>;
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.1.1", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.1.0.0", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.2.1", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.2.0.0", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.3.1", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.3.0.0", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.4.1", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.4.0.0", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.5.1", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.5.0.0", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.9.0", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.9.1.0", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.9.1.1", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.9.1.2", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.7.2", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.7.1", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.8.3", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.8.1", 1.0, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.9.1.3", 0.1, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.9.1.4", 0.1, true));
    ArrayPush(panels, WardrobeTabsIntroPanel.Make("1.9", 1.0, false));
    return panels;
}

// Notes where every panel is now; true if any changed since the last look, or this is the first.
public func WardrobeTabsLookAtIntroPanels(root: ref<inkCompoundWidget>, panels: array<ref<WardrobeTabsIntroPanel>>) -> Bool {
    let moving: Bool = false;
    for panel in panels {
        let widget: ref<inkWidget> = WardrobeTabsWidgetAt(root, panel.path);
        if IsDefined(widget) {
            let opacity: Float = widget.GetOpacity();
            let at: Vector2 = widget.GetTranslation();
            panel.still = panel.looked && AbsF(opacity - panel.seen) < 0.0005 && AbsF(at.X - panel.seenAt.X) < 0.05 && AbsF(at.Y - panel.seenAt.Y) < 0.05;
            panel.looked = true;
            panel.seen = opacity;
            panel.seenAt = at;
            if !panel.still {
                moving = true;
            }
        }
    }
    return moving;
}

// Gives every panel that stands still below its end opacity the Intro's end values, and lists them.
// Visibility is not asked: at opacity 0 the game reports every widget as hidden, and a widget that a
// mod hid stays hidden whatever its opacity (both seen in game). Only the RELATED list ("1.9") is
// also shown, which no script hides.
public func WardrobeTabsPutBackIntroPanels(root: ref<inkCompoundWidget>, panels: array<ref<WardrobeTabsIntroPanel>>) -> String {
    let written: String = "";
    for panel in panels {
        let widget: ref<inkWidget> = WardrobeTabsWidgetAt(root, panel.path);
        if IsDefined(widget) && panel.still && widget.GetOpacity() < panel.opacity - 0.01 {
            widget.SetOpacity(panel.opacity);
            if panel.slides {
                widget.SetTranslation(new Vector2(0.0, 0.0));
            }
            if Equals(panel.path, "1.9") {
                widget.SetVisible(true);
            }
            written += " " + panel.path + " (" + NameToString(widget.GetName()) + ")";
        }
    }
    return written;
}

// The inventory V under the wardrobe (Nexus bug 1184412).
//
// Equipment-EX slides the inventory's V (m_paperDollWidget) to where the wardrobe's preview
// image sits (the image's left margin) and hides it there; the image shows the same puppet
// from then on. MIME (Mouse Interactive Model Enhancement, Nexus 35483) shows every hidden
// ancestor of the puppet's controller again at opacity 0.01 while the wardrobe is open
// (MimeExCheck), so V keeps animating. Under plain Equipment-EX that faint V sits at the
// image's place, presumably right behind it (Equipment-EX swaps one for the other there; that
// the two are the same size and scale is not checked). This mod moves the image sideways (PreviewShift) and, for FEET, down, so
// the faint V showed beside the wardrobe's V as a dark double.
//
// While the wardrobe is open and its image is shown, a visible inventory V follows the
// image's offset. Without such a mod the inventory V stays hidden and nothing is moved.
// Closing needs no undo: vanilla's slide back to the centre starts from wherever V is.

// The open inventory, for the wardrobe's watcher: the two screens share no other path.
@addField(PlayerPuppet)
public let m_wtInventory: wref<gameuiInventoryGameController>;

@wrapMethod(gameuiInventoryGameController)
protected cb func OnInitialize() -> Bool {
    let result: Bool = wrappedMethod();
    let player: ref<PlayerPuppet> = WardrobeTabsLocalPlayer(this.GetPlayerControlledObject());
    if IsDefined(player) {
        player.m_wtInventory = this;
    }
    return result;
}

public func WardrobeTabsLocalPlayer(owner: ref<GameObject>) -> ref<PlayerPuppet> {
    if !IsDefined(owner) {
        return null;
    }
    return GameInstance.GetPlayerSystem(owner.GetGame()).GetLocalPlayerMainGameObject() as PlayerPuppet;
}

// Where the inventory V belongs while the wardrobe's image is shown: Equipment-EX's slide
// target (the image's left margin, 0) plus the image's own offset.
public func WardrobeTabsPaperdollTarget(imageMargin: inkMargin, imageOffset: Vector2) -> Vector2 {
    return new Vector2(imageMargin.left + imageOffset.X, imageOffset.Y);
}

// Called from the wardrobe's watcher tick (WardrobeTabsWatchPaperdoll).
@addMethod(gameuiInventoryGameController)
public func WardrobeTabsAlignPaperdoll() -> Void {
    if !this.m_wardrobeReady {
        return;
    }
    // The image is hidden while Equipment-EX slides V in or out; V is left to the slide then.
    let image: wref<inkWidget> = this.GetChildWidgetByPath(n"wardrobe/wrapper/preview");
    if !IsDefined(image) || !image.IsVisible() {
        return;
    }
    let doll: wref<inkWidget> = inkWidgetRef.Get(this.m_paperDollWidget);
    if !IsDefined(doll) || !doll.IsVisible() {
        return;
    }
    let target: Vector2 = WardrobeTabsPaperdollTarget(image.GetMargin(), image.GetTranslation());
    let now: Vector2 = doll.GetTranslation();
    if AbsF(now.X - target.X) < 0.5 && AbsF(now.Y - target.Y) < 0.5 {
        return;
    }
    // Sideways once per opening; the FEET lift follows without a line.
    if AbsF(now.X - target.X) >= 0.5 {
        ModLog(n"WardrobeTabs", "Inventory V is shown under the wardrobe (MIME or a similar mod): moved with the preview, "
            + FloatToStringPrec(now.X, 0) + " to " + FloatToStringPrec(target.X, 0));
    }
    doll.SetTranslation(target);
}

public func WardrobeTabsWidgetAt(root: ref<inkCompoundWidget>, path: String) -> ref<inkWidget> {
    let widget: ref<inkWidget> = root;
    let parts: array<String> = StrSplit(path, ".");
    for part in parts {
        let compound: ref<inkCompoundWidget> = widget as inkCompoundWidget;
        let index: Int32 = StringToInt(part);
        if !IsDefined(compound) || index >= compound.GetNumChildren() {
            return null;
        }
        widget = compound.GetWidgetByIndex(index);
    }
    return widget;
}
