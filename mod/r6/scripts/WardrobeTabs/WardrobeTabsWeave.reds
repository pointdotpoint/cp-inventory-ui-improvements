module EquipmentEx

// WEAVE (Nexus 28273) replaces Equipment-EX's EquipmentEx.reds with a fork that opens much
// faster with thousands of items: it sorts by a cached key and builds each item's
// UIInventoryItem (InventoryGridItemData.Item) only when its card is first shown
// (EnsureUIItem), keeping the ID and name in m_cachedItemID / m_cachedItemName. So with WEAVE
// Item is null on every card not yet shown, and the mod reads items through these helpers.
// Each has a WEAVE and a plain Equipment-EX version, picked when the scripts compile.

@if(ModuleExists("WEAVE"))
public func WardrobeTabsItemID(item: ref<InventoryGridItemData>) -> ItemID {
    if IsDefined(item.Item) {
        return item.Item.GetID();
    }
    return item.m_cachedItemID;
}

@if(!ModuleExists("WEAVE"))
public func WardrobeTabsItemID(item: ref<InventoryGridItemData>) -> ItemID {
    if IsDefined(item.Item) {
        return item.Item.GetID();
    }
    let none: ItemID;
    return none;
}

// The item's name before CleanName, as plain Equipment-EX gives it: the built item's name, or
// for an item not built yet WEAVE's cached name. That cache is blank for names that never
// resolve (some mods' items), where the card shows "LocKey#...", so those take the record's
// key the same way.
@if(ModuleExists("WEAVE"))
public func WardrobeTabsRawName(item: ref<InventoryGridItemData>) -> String {
    if IsDefined(item.Item) {
        return GetLocalizedText(item.Item.GetName());
    }
    if StrLen(StrReplaceAll(item.m_cachedItemName, " ", "")) > 0 {
        return item.m_cachedItemName;
    }
    let record: ref<Item_Record> = TweakDBInterface.GetItemRecord(ItemID.GetTDBID(item.m_cachedItemID));
    if !IsDefined(record) {
        return "";
    }
    return GetLocalizedText(LocKeyToString(record.DisplayName()));
}

@if(!ModuleExists("WEAVE"))
public func WardrobeTabsRawName(item: ref<InventoryGridItemData>) -> String {
    if !IsDefined(item.Item) {
        return "";
    }
    return GetLocalizedText(item.Item.GetName());
}

public func WardrobeTabsItemEquipped(outfits: ref<OutfitSystem>, item: ref<InventoryGridItemData>) -> Bool {
    if IsDefined(item.Item) {
        return item.Item.IsEquipped();
    }
    return outfits.IsEquipped(WardrobeTabsItemID(item));
}

// Builds the item now: worn items need their icon for the body column.
@if(ModuleExists("WEAVE"))
public func WardrobeTabsEnsureBuilt(item: ref<InventoryGridItemData>) -> Void {
    if !IsDefined(item.Item) {
        item.EnsureUIItem();
    }
}

@if(!ModuleExists("WEAVE"))
public func WardrobeTabsEnsureBuilt(item: ref<InventoryGridItemData>) -> Void {}

// An item the mod built itself (a worn item missing from the list) gets the fields WEAVE's
// filters and card controller read, and is marked built so WEAVE leaves its Item alone.
@if(ModuleExists("WEAVE"))
public func WardrobeTabsMarkBuilt(item: ref<InventoryGridItemData>, data: InventoryItemData, slotID: TweakDBID, player: ref<GameObject>, name: String) -> Void {
    item.m_rawItemData = data;
    item.m_hasRawData = true;
    item.m_slotIDForMake = slotID;
    item.m_playerRef = player;
    item.m_isBuilt = true;
    item.m_isEquipped = true;
    item.m_cachedItemID = data.ID;
    item.m_cachedItemName = name;
    item.SortKey = TDBID.ToStringDEBUG(ItemID.GetTDBID(data.ID));
    item.IsVisible = true;
}

@if(!ModuleExists("WEAVE"))
public func WardrobeTabsMarkBuilt(item: ref<InventoryGridItemData>, data: InventoryItemData, slotID: TweakDBID, player: ref<GameObject>, name: String) -> Void {}

// WEAVE up to 1.6 puts a copy of the worn item first in its slot (its "Pin Equipped Items to the
// Front" setting). The mod marks the worn item itself, so the copy is dropped. A copy has the
// same ItemID as the original further down; WEAVE's own mark (m_isEquippedDisplayCopy) is not
// read, since 1.5 and 1.7 lack that field and a missing field stops every script mod from
// compiling.
@if(ModuleExists("WEAVE"))
public func WardrobeTabsDropDisplayCopies(slot: ref<InventoryGridSlotData>) -> Void {
    while WardrobeTabsFirstIsCopy(slot) {
        ArrayErase(slot.Children, 0);
    }
}

@if(!ModuleExists("WEAVE"))
public func WardrobeTabsDropDisplayCopies(slot: ref<InventoryGridSlotData>) -> Void {}

@if(ModuleExists("WEAVE"))
public func WardrobeTabsFirstIsCopy(slot: ref<InventoryGridSlotData>) -> Bool {
    if ArraySize(slot.Children) < 2 || !slot.Children[0].m_isEquipped {
        return false;
    }
    let index: Int32 = 1;
    while index < ArraySize(slot.Children) {
        if slot.Children[index].m_cachedItemID == slot.Children[0].m_cachedItemID {
            return true;
        }
        index += 1;
    }
    return false;
}

// WEAVE 1.7 shows one row per worn record: its filter hides a second owned copy of a worn item
// (m_duplicateEquipped). Those are marked here so the mod's counts leave them out too. Only
// items that repeat a worn record are looked up, by the field's name, which older WEAVEs lack.
@if(ModuleExists("WEAVE"))
public func WardrobeTabsMarkHidden(slot: ref<InventoryGridSlotData>) -> Void {
    slot.m_wtHiddenCount = 0;
    let worn: array<TweakDBID>;
    for child in slot.Children {
        child.m_wtHidden = false;
        if child.m_isEquipped {
            let record: TweakDBID = ItemID.GetTDBID(child.m_cachedItemID);
            if !ArrayContains(worn, record) {
                ArrayPush(worn, record);
            } else if WardrobeTabsIsDuplicate(child) {
                child.m_wtHidden = true;
                slot.m_wtHiddenCount += 1;
            }
        }
    }
}

@if(!ModuleExists("WEAVE"))
public func WardrobeTabsMarkHidden(slot: ref<InventoryGridSlotData>) -> Void {}

// A field only some versions of Equipment-EX or WEAVE have. The game registers script fields
// without their m_ prefix, so that is the name to look up; the written name is tried too.
// GetClassOf gives the declared type of what it gets, so callers pass it their own typed object.
public func WardrobeTabsProp(type: ref<ReflectionClass>, name: CName, written: CName) -> ref<ReflectionProp> {
    if !IsDefined(type) {
        return null;
    }
    let prop: ref<ReflectionProp> = type.GetProperty(name);
    return IsDefined(prop) ? prop : type.GetProperty(written);
}

// Equipment-EX 1.3 and WEAVE 1.6 and later fill the save popup with the outfit last used (older
// ones leave it empty), which they find by the items. After a change to a copy that could be the
// original's name, and confirming it overwrites that one: the linked outfit's name goes there.
// WEAVE looks it up again while the look is unchanged, so then it can still be another outfit
// with the same items.
public func WardrobeTabsSuggestName(system: ref<OutfitSystem>) -> Void {
    if !IsNameValid(system.m_wtLinked) {
        return;
    }
    let prop: ref<ReflectionProp> = WardrobeTabsProp(Reflection.GetClassOf(ToVariant(system)), n"lastUsedOutfit", n"m_lastUsedOutfit");
    if IsDefined(prop) {
        prop.SetValue(ToVariant(system), ToVariant(system.m_wtLinked));
    }
}

@if(ModuleExists("WEAVE"))
public func WardrobeTabsIsDuplicate(item: ref<InventoryGridItemData>) -> Bool {
    let prop: ref<ReflectionProp> = WardrobeTabsProp(Reflection.GetClassOf(ToVariant(item)), n"duplicateEquipped", n"m_duplicateEquipped");
    if !IsDefined(prop) {
        return false;
    }
    let value: Variant = prop.GetValue(ToVariant(item));
    return FromVariant<Bool>(value);
}

// After an equip WEAVE updates its items' worn and duplicate marks from the slots it finds in
// the grid's source (RefreshEquippedStates). The mod leaves only the shown items there, so the
// marks stayed as they were at the last full refill, and WEAVE's filters hid or kept the wrong
// items. A single equip never refilled the grid; putting on a saved outfit did up to 1.6, and
// in 1.7 does so only when items change slots. WEAVE's own refresh is run on a stand-in source
// with the mod's slots; the grid's view stays bound to the real one.
@if(ModuleExists("WEAVE"))
public func WardrobeTabsRefreshEquipped(screen: ref<WardrobeScreenController>) -> Void {
    let slots: array<ref<IScriptable>>;
    for slot in screen.m_wtSlots {
        ArrayPush(slots, slot);
    }
    let shown: ref<ScriptableDataSource> = screen.m_inventoryGridDataSource;
    let standIn: ref<ScriptableDataSource> = new ScriptableDataSource();
    standIn.Reset(slots);
    screen.m_inventoryGridDataSource = standIn;
    screen.RefreshEquippedStates();
    screen.m_inventoryGridDataSource = shown;
    for slot in screen.m_wtSlots {
        WardrobeTabsMarkHidden(slot);
    }
}

@if(!ModuleExists("WEAVE"))
public func WardrobeTabsRefreshEquipped(screen: ref<WardrobeScreenController>) -> Void {}

// WEAVE's InventoryGridDataView.UpdateView skips its filter pass unless one of its own
// filters changed, so after the mod refills the grid the new items would keep stale
// visibility. Marking it dirty forces the pass, as Equipment-EX's UpdateView always runs it.
@if(ModuleExists("WEAVE"))
public func WardrobeTabsForceFilterPass(view: ref<InventoryGridDataView>) -> Void {
    view.InvalidateEquippedState();
}

@if(!ModuleExists("WEAVE"))
public func WardrobeTabsForceFilterPass(view: ref<InventoryGridDataView>) -> Void {}

// Whether the worn items are outfit `name` (n"" = no outfit active), decided as Equipment-EX's
// OutfitSystem.IsEquipped(name) does: by the items' hash. WEAVE's IsEquipped(name) compares
// with the outfit last loaded by name instead, which a save or UPDATE does not set, so after
// UPDATE the bar showed the look as edited; the hash works with both.
public func WardrobeTabsOutfitWorn(system: ref<OutfitSystem>, name: CName) -> Bool {
    return system.m_state.IsActive() ? system.m_state.IsOutfit(name) : Equals(name, n"");
}
