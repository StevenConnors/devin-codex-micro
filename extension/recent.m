#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>

typedef AXUIElementRef AX;
static id attr(id item, NSString *name) {
    CFTypeRef value = NULL;
    AXUIElementCopyAttributeValue((__bridge AX)item, (__bridge CFStringRef)name, &value);
    return CFBridgingRelease(value);
}

static BOOL hasClass(id node, NSString *name) {
    return [attr(node, @"AXDOMClassList") containsObject:name];
}

static BOOL recentLabel(id node, int depth) {
    if ([attr(node, @"AXRole") isEqual:@"AXStaticText"])
        return [attr(node, @"AXValue") isEqual:@"Recent"];
    if (depth > 0) for (id child in attr(node, @"AXChildren"))
        if (recentLabel(child, depth-1)) return YES;
    return NO;
}

static id recentList(id node, BOOL sidebar, int depth) {
    if (depth > 65) return nil;
    NSString *role = attr(node, @"AXRole");
    if ([role isEqual:@"AXGroup"]) {
        if (hasClass(node, @"group/sidebar")) sidebar = YES;
        if (sidebar && hasClass(node, @"group/sidebar-label-row") && recentLabel(node, 5)) {
            for (id sibling in attr(attr(node, @"AXParent"), @"AXChildren"))
                if ([attr(sibling, @"AXRole") isEqual:@"AXList"]) return sibling;
            return nil;
        }
        if (hasClass(node, @"@container/chat-history-container")) return nil;
    }
    if ([role isEqual:@"AXList"] || [role isEqual:@"AXButton"] ||
        [role isEqual:@"AXStaticText"] || [role isEqual:@"AXTabGroup"]) return nil;
    for (id child in attr(node, @"AXChildren")) {
        id result = recentList(child, sidebar, depth+1);
        if (result) return result;
    }
    return nil;
}

static CGRect bounds(id node) {
    CGRect result = CGRectZero;
    id pos = attr(node, @"AXPosition"), size = attr(node, @"AXSize");
    if (!pos || !size ||
        !AXValueGetValue((__bridge AXValueRef)pos, kAXValueCGPointType, &result.origin) ||
        !AXValueGetValue((__bridge AXValueRef)size, kAXValueCGSizeType, &result.size)) return CGRectZero;
    return result;
}

static CGRect viewport(id list, id window) {
    CGRect clip = bounds(window);
    id parent = attr(list, @"AXParent");
    for (id child in attr(parent, @"AXChildren")) {
        if (hasClass(child, @"group/sidebar-label-row")) {
            CGFloat top = MAX(CGRectGetMaxY(bounds(child)), CGRectGetMinY(clip));
            clip = CGRectMake(clip.origin.x, top, clip.size.width, CGRectGetMaxY(clip)-top);
        }
    }
    for (int i=0; parent && i<12; i++,parent=attr(parent, @"AXParent")) {
        if (hasClass(parent, @"overflow-y-auto") || hasClass(parent, @"group/sidebar"))
            clip = CGRectIntersection(clip, bounds(parent));
        if (hasClass(parent, @"group/sidebar")) return clip;
    }
    return CGRectZero;
}

static NSString *normalizedLabel(id value) {
    if (![value isKindOfClass:NSString.class]) return @"";
    NSCharacterSet *trim = [NSCharacterSet characterSetWithCharactersInString:@" \t\r\n.…"];
    return [[value stringByTrimmingCharactersInSet:trim] lowercaseString];
}

static NSString *labelState(NSString *label) {
    if ([label hasPrefix:@"action required:"] ||
        [@[@"action required", @"waiting for approval", @"waiting for mcp authentication",
           @"approve session", @"approve sessions", @"approve skill", @"approve workflow",
           @"review pr", @"blocked", @"needs you", @"waiting for response",
           @"devin is awaiting your response", @"awaiting instructions",
           @"waiting for your input", @"waiting for input", @"waiting for user input",
           @"waiting for your response", @"waiting for your approval", @"requires input", @"needs input",
           @"devin is awaiting instructions", @"devin needs your attention",
           @"devin is waiting for your input", @"devin is waiting for your input to proceed",
           @"devin has stopped and is waiting for your input"] containsObject:label])
        return @"waiting";
    if ([@[@"error", @"failed", @"devin encountered an error", @"environment crashed",
           @"crashed"] containsObject:label])
        return @"error";
    if ([label isEqual:@"pr is ready"] || [label isEqual:@"stack is ready"])
        return @"review";
    // Waiting on CI, a machine or another agent is still work in progress.
    if ([label isEqual:@"working"] || [label isEqual:@"thinking"] || [label isEqual:@"waiting"] ||
        ([label hasPrefix:@"working (~"] && [label hasSuffix:@" left)"]) ||
        [label hasPrefix:@"waiting for "] || [label hasPrefix:@"devin is waiting for "])
        return @"working";
    if ([@[@"finished", @"finished working", @"unread", @"unread update",
           @"unread messages"] containsObject:label])
        return @"unread";
    return nil;
}

static void collectStates(NSArray *children, id link, NSString *title, NSMutableSet *states, int depth) {
    for (id item in children) {
        if ([item isEqual:link]) continue;
        NSString *role = attr(item, @"AXRole");
        BOOL badge = [role isEqual:@"AXLink"] || [role isEqual:@"AXPopUpButton"];
        BOOL group = [role isEqual:@"AXGroup"];
        BOOL text = [role isEqual:@"AXStaticText"];
        if (!badge && !text && !group && ![role isEqual:@"AXImage"] && ![role isEqual:@"AXButton"]) continue;
        if (group) {
            NSArray *classes = attr(item, @"AXDOMClassList");
            if ([classes containsObject:@"group/button"] || [classes containsObject:@"opacity-0"] ||
                [classes containsObject:@"grid-rows-[0fr]"]) continue;
        }
        NSString *label = text ? normalizedLabel(attr(item, @"AXValue")) : nil;
        if (!label.length) label = normalizedLabel(attr(item, @"AXDescription"));
        if (!label.length) label = normalizedLabel(attr(item, @"AXTitle"));
        if (label.length && ![label isEqual:title]) {
            NSString *state = labelState(label);
            if (state) [states addObject:state];
            if (badge && [label containsString:@"open pull request"] && ![label containsString:@"draft"] &&
                hasClass(item, @"text-green")) [states addObject:@"review"];
        }
        // A badge can have a separate action tooltip alongside its visible label.
        if (!text) {
            NSString *help = normalizedLabel(attr(item, @"AXHelp"));
            NSString *state = help.length && ![help isEqual:title] ? labelState(help) : nil;
            if (state) [states addObject:state];
        }
        if (group && depth > 0)
            collectStates(attr(item, @"AXChildren"), link, title, states, depth-1);
    }
}

static NSString *sidebarState(NSArray *children, id link) {
    NSMutableSet *states = [NSMutableSet set];
    NSString *title = normalizedLabel(attr(link, @"AXDescription"));
    if (!title.length) title = normalizedLabel(attr(link, @"AXTitle"));
    collectStates(children, link, title, states, 2);
    // A request for the user takes precedence regardless of badge order.
    for (NSString *state in @[@"waiting", @"error", @"review", @"working", @"unread"])
        if ([states containsObject:state]) return state;
    return @"assigned";
}

static void collect(CGRect clip, id node, NSMutableArray *rows, int depth) {
    if (rows.count >= 6 || depth > 24) return;
    if (hasClass(node, @"opacity-0") || hasClass(node, @"grid-rows-[0fr]")) return;
    NSArray *children = attr(node, @"AXChildren");
    if (hasClass(node, @"group/button")) {
        // Only the full-row link identifies the chat. Status badges also have links.
        for (id child in children) {
            if (![attr(child, @"AXRole") isEqual:@"AXLink"] || !hasClass(child, @"inset-0")) continue;
            NSString *path = [attr(child, @"AXURL") path];
            if (![path hasPrefix:@"/sessions/"] || !CGRectIntersectsRect(clip, bounds(child))) return;
            [rows addObject:@{@"id": [path substringFromIndex:10],
                              @"selected": @([attr(child, @"AXARIACurrent") isEqual:@"page"] || hasClass(child, @"active")),
                              @"state": sidebarState(children, child),
                              @"title": attr(child, @"AXDescription") ?: @"Untitled"}];
            return;
        }
        return;
    }
    for (id child in children) {
        if (rows.count >= 6) break;
        collect(clip, child, rows, depth+1);
    }
}

static void collectCurrent(id node, NSMutableArray *links, int depth) {
    if (depth > 24 || hasClass(node, @"opacity-0") ||
        hasClass(node, @"grid-rows-[0fr]")) return;
    if (hasClass(node, @"group/button")) {
        for (id child in attr(node, @"AXChildren")) {
            if ([attr(child, @"AXRole") isEqual:@"AXLink"] && hasClass(child, @"inset-0") &&
                [attr(child, @"AXARIACurrent") isEqual:@"page"]) [links addObject:child];
        }
        return;
    }
    // A current link outside a recognized row is ambiguous, not "no current chat".
    if ([attr(node, @"AXARIACurrent") isEqual:@"page"]) {
        [links addObject:NSNull.null];
        return;
    }
    for (id child in attr(node, @"AXChildren")) collectCurrent(child, links, depth+1);
}

static NSString *currentSession(id list, CGRect clip) {
    NSMutableArray *links = [NSMutableArray array];
    collectCurrent(list, links, 0);
    // Desktop can expose a full-row link and a title link for the same chat.
    NSString *path = nil;
    BOOL visible = NO;
    for (id link in links) {
        if (link == NSNull.null) return nil;
        NSString *candidate = [attr(link, @"AXURL") path];
        if (![candidate hasPrefix:@"/sessions/"] || (path && ![candidate isEqual:path])) return nil;
        path = candidate;
        visible |= CGRectIntersectsRect(clip, bounds(link));
        if (![attr(link, @"AXARIACurrent") isEqual:@"page"]) return nil;
    }
    if (!links.count) return @"";
    return visible ? [path substringFromIndex:10] : nil;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        NSRunningApplication *devin = [NSRunningApplication runningApplicationsWithBundleIdentifier:@"com.exafunction.windsurf"].firstObject;
        if (![devin.bundleURL.lastPathComponent isEqual:@"Devin.app"] || !AXIsProcessTrusted()) return 1;
        id app = CFBridgingRelease(AXUIElementCreateApplication(devin.processIdentifier));
        AXUIElementSetAttributeValue((__bridge AX)app, CFSTR("AXManualAccessibility"), kCFBooleanTrue);
        id window = attr(app, @"AXFocusedWindow");
        if (!window || [attr(window, @"AXMinimized") boolValue]) return 2;
        id list = recentList(window, NO, 0);
        if (argc == 2 && !strcmp(argv[1], "--current")) {
            NSString *session = list ? currentSession(list, viewport(list, window)) : nil;
            if (session && devin.active && [window isEqual:attr(app, @"AXFocusedWindow")])
                puts(session.length ? session.UTF8String : "none");
            return 0;
        }
        if (!list) return 3;
        NSMutableArray *rows = [NSMutableArray array];
        collect(viewport(list, window), list, rows, 0);
        if (![window isEqual:attr(app, @"AXFocusedWindow")]) return 4;
        NSData *data = [NSJSONSerialization dataWithJSONObject:rows options:0 error:NULL];
        if (!data) return 5;
        fwrite(data.bytes, 1, data.length, stdout);
        return 0;
    }
}
