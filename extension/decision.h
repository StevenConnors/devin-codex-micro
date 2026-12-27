// Only match paired, single-request buttons inside an Agents transcript card.
static NSString *buttonLabel(id node) {
    NSString *title = attr(node, @"AXTitle");
    return title.length ? title : attr(node, @"AXDescription");
}

static BOOL decisionLabel(NSString *label, BOOL approve) {
    if (!label) return NO;
    return approve ? [@[@"Approve", @"Allow once"] containsObject:label]
                   : [@[@"Decline", @"Deny", @"Reject"] containsObject:label];
}

static BOOL cardButtons(id node, NSMutableArray *buttons, int depth) {
    if (depth > 20) return NO;
    NSString *role = attr(node, @"AXRole");
    if ([role isEqual:@"AXButton"]) {
        NSString *label = buttonLabel(node);
        if (decisionLabel(label, YES) || decisionLabel(label, NO)) [buttons addObject:node];
        return YES;
    }
    if ([role isEqual:@"AXCheckBox"] && [attr(node, @"AXValue") boolValue]) return NO;
    if ([role isEqual:@"AXWebArea"] || [role isEqual:@"AXTextArea"] ||
        [role isEqual:@"AXStaticText"] || [role isEqual:@"AXLink"]) return YES;
    if (depth && hasClass(node, @"group/artifact")) return NO;
    for (id child in attr(node, @"AXChildren"))
        if (!cardButtons(child, buttons, depth+1)) return NO;
    return YES;
}

static NSArray *decisionPair(id app, id card) {
    NSMutableArray *buttons = [NSMutableArray array];
    if (!cardButtons(card, buttons, 0) || buttons.count != 2) return nil;
    id yes = buttons.firstObject, no = buttons.lastObject;
    if (!decisionLabel(buttonLabel(yes), YES)) { yes = buttons.lastObject; no = buttons.firstObject; }
    if (!decisionLabel(buttonLabel(yes), YES) || !decisionLabel(buttonLabel(no), NO)) return nil;
    if (!visibleButton(app, yes) || !visibleButton(app, no)) return nil;
    return @[yes, no];
}

static void findDecisions(id app, id node, BOOL web, BOOL history, NSMutableArray *pairs, int depth) {
    if (depth > 90 || pairs.count > 1) return;
    NSString *role = attr(node, @"AXRole");
    if ([role isEqual:@"AXWebArea"]) {
        if (web) return;
        web = YES;
    }
    if ([role isEqual:@"AXButton"] || [role isEqual:@"AXStaticText"] ||
        [role isEqual:@"AXTextArea"] || [role isEqual:@"AXLink"]) return;
    if ([role isEqual:@"AXGroup"]) {
        if (hasClass(node, @"group/sidebar") || hasClass(node, @"group/message-wrapper") ||
            hasClass(node, @"group/beard-band")) return;
        if (web && hasClass(node, @"@container/chat-history-container")) history = YES;
        if (history && hasClass(node, @"group/artifact")) {
            NSArray *pair = decisionPair(app, node);
            if (pair) [pairs addObject:pair];
            return;
        }
    }
    for (id child in attr(node, @"AXChildren")) findDecisions(app, child, web, history, pairs, depth+1);
}

static id requestButton(id app, id window, BOOL approve) {
    NSMutableArray *pairs = [NSMutableArray array];
    findDecisions(app, window, NO, NO, pairs, 0);
    if (pairs.count != 1) return nil;
    id target = pairs.firstObject[approve ? 0 : 1];
    if (![attr(target, @"AXEnabled") boolValue] || !decisionLabel(buttonLabel(target), approve)) return nil;
    return target;
}
