#ifndef COMPOSER_TEST
#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>

typedef AXUIElementRef AX;
static BOOL inspectionFailed;
static BOOL visibleButton(id app, id target);

static id attr(id item, NSString *name) {
    CFTypeRef value = NULL;
    AXError error = AXUIElementCopyAttributeValue((__bridge AX)item, (__bridge CFStringRef)name, &value);
    // Optional attributes are often absent. An interrupted scan is never evidence of idle.
    if (error != kAXErrorSuccess && error != kAXErrorNoValue && error != kAXErrorAttributeUnsupported)
        inspectionFailed = YES;
    return CFBridgingRelease(value);
}

static BOOL hasClass(id item, NSString *name) {
    NSArray *classes = attr(item, @"AXDOMClassList");
    return [classes isKindOfClass:NSArray.class] && [classes containsObject:name];
}
#endif

// Stay in Desktop's own web area. Never descend into previews or chat history.
static BOOL findComposers(id node, BOOL inWeb, NSMutableArray *matches, int depth) {
    if (depth > 90) return NO;
    NSString *role = attr(node, @"AXRole");
    if (!role) return NO;
    if ([role isEqual:@"AXWebArea"]) {
        if (inWeb) return YES;
        inWeb = YES;
    }
    if ([role isEqual:@"AXGroup"]) {
        NSArray *classes = attr(node, @"AXDOMClassList");
        if (classes && ![classes isKindOfClass:NSArray.class]) return NO;
        if ([classes containsObject:@"@container/chat-history-container"] ||
            [classes containsObject:@"group/sidebar"]) return YES;
        if (inWeb && [classes containsObject:@"group/beard-band"]) {
            [matches addObject:node];
            return matches.count == 1;
        }
    }
    if ([role isEqual:@"AXButton"] || [role isEqual:@"AXStaticText"] || [role isEqual:@"AXTextArea"]) return YES;
    NSArray *children = attr(node, @"AXChildren");
    if (!depth && !children.count) return NO;
    for (id child in children)
        if (!findComposers(child, inWeb, matches, depth+1)) return NO;
    return YES;
}

// Keep disabled controls in the scan. During transcription they may be the
// only indication that pressing Return could submit an incomplete draft.
static BOOL scanVoiceControls(id node, NSMutableDictionary *controls, int depth) {
    if (depth > 16) return NO;
    NSString *role = attr(node, @"AXRole");
    if (!role) return NO;
    if ([role isEqual:@"AXWebArea"] || [role isEqual:@"AXTextArea"] || [role isEqual:@"AXTextField"]) return YES;
    NSString *description = attr(node, @"AXDescription");
    NSString *title = attr(node, @"AXTitle");
    NSString *value = [role isEqual:@"AXStaticText"] ? attr(node, @"AXValue") : nil;
    for (NSString *label in @[description ?: @"", title ?: @"", value ?: @""]) {
        if ([label isEqual:@"Processing…"] || [label isEqual:@"Processing..."]) return NO;
        // Desktop can expose the same button under both its title and its accessible name.
        NSString *key = [label isEqual:@"Send voice message"] ? @"Stop and send" : label;
        if (![@[@"Record voice prompt", @"Send", @"Stop and edit", @"Stop and send"] containsObject:key]) continue;
        if (![role isEqual:@"AXButton"]) return NO;
        id previous = [controls objectForKey:key];
        if (previous && previous != node) return NO;
        [controls setObject:node forKey:key];
    }
    if ([role isEqual:@"AXButton"] || [role isEqual:@"AXStaticText"]) return YES;
    for (id child in attr(node, @"AXChildren"))
        if (!scanVoiceControls(child, controls, depth+1)) return NO;
    return YES;
}

static NSString *composerLabel(id button) {
    NSString *description = attr(button, @"AXDescription");
    return description.length ? description : attr(button, @"AXTitle");
}

// "Enter" is an explicit result, never a fallback after attempting AXPress.
static NSString *enterAction(id app, id composer, id *target) {
    if (!composer) return @"Enter";
    NSMutableDictionary *controls = [NSMutableDictionary dictionary];
    if (!scanVoiceControls(composer, controls, 0)) return nil;
    id edit = [controls objectForKey:@"Stop and edit"];
    id send = [controls objectForKey:@"Stop and send"];
    if (!edit && !send) {
        if ([controls objectForKey:@"Record voice prompt"] || [controls objectForKey:@"Send"]) return @"Enter";
        return nil;
    }
    if (!edit || !send || edit == send || controls.count != 2) return nil;
    if (![attr(edit, @"AXEnabled") boolValue] || ![attr(send, @"AXEnabled") boolValue] ||
        !visibleButton(app, edit) || !visibleButton(app, send)) return nil;
    if (![composerLabel(edit) isEqual:@"Stop and edit"]) return nil;
    NSString *label = composerLabel(send);
    if (![label isEqual:@"Stop and send"] && ![label isEqual:@"Send voice message"]) return nil;
    *target = send;
    return label;
}

#ifndef COMPOSER_TEST
static void findButtons(id node, NSArray *labels, NSMutableArray *matches, int depth) {
    if (depth > 16 || matches.count > 1) return;
    NSString *role = attr(node, @"AXRole");
    if ([role isEqual:@"AXButton"]) {
        NSString *label = attr(node, @"AXDescription");
        if (label && [labels containsObject:label] && [attr(node, @"AXEnabled") boolValue])
            [matches addObject:node];
        return;
    }
    if ([role isEqual:@"AXWebArea"] || [role isEqual:@"AXTextArea"]) return;
    for (id child in attr(node, @"AXChildren")) findButtons(child, labels, matches, depth+1);
}

static BOOL visibleButton(id app, id target) {
    CGPoint origin;
    CGSize size;
    id pos = attr(target, @"AXPosition"), dimensions = attr(target, @"AXSize");
    if (!pos || !dimensions ||
        !AXValueGetValue((__bridge AXValueRef)pos, kAXValueCGPointType, &origin) ||
        !AXValueGetValue((__bridge AXValueRef)dimensions, kAXValueCGSizeType, &size) ||
        size.width <= 0 || size.height <= 0) return NO;
    AX hit = NULL;
    AXUIElementCopyElementAtPosition((__bridge AX)app, origin.x + size.width/2, origin.y + size.height/2, &hit);
    id item = CFBridgingRelease(hit);
    for (int i = 0; item && i < 6; i++, item = attr(item, @"AXParent")) {
        if ([item isEqual:target]) return YES;
    }
    return NO;
}

#include "decision.h"

static int fail(const char *reason) { puts(reason); return 1; }

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc < 2 || argc > 3) return 2;
        NSString *action = @(argv[1]);
        BOOL check = argc == 3 && !strcmp(argv[2], "--check");
        if (argc == 3 && !check) return 2;
        NSArray *labels = @{@"voice": @[@"Record voice prompt", @"Stop and edit"],
                            @"send": @[@"Send", @"Stop and send"]}[action];
        BOOL approve = [action isEqual:@"approve"];
        BOOL decision = approve || [action isEqual:@"decline"];
        BOOL enter = [action isEqual:@"enter"];
        if (!labels && !decision && !enter) return 2;
        NSTimeInterval start = NSProcessInfo.processInfo.systemUptime;
        NSRunningApplication *devin = NSWorkspace.sharedWorkspace.frontmostApplication;
        if (![devin.bundleIdentifier isEqual:@"com.exafunction.windsurf"] ||
            ![devin.bundleURL.lastPathComponent isEqual:@"Devin.app"])
            return fail("Focus Devin Desktop first.");
        if (!AXIsProcessTrusted()) return fail("Allow Devin in Privacy & Security → Accessibility.");
        id app = CFBridgingRelease(AXUIElementCreateApplication(devin.processIdentifier));
        AXUIElementSetAttributeValue((__bridge AX)app, CFSTR("AXManualAccessibility"), kCFBooleanTrue);
        id window = attr(app, @"AXFocusedWindow");
        if (!window || [attr(window, @"AXMinimized") boolValue]) return fail("Focus a Devin window.");
        id focused = enter ? attr(app, @"AXFocusedUIElement") : nil;
        id target = nil;
        NSString *label;
        if (decision) {
            target = requestButton(app, window, approve);
            if (!target) return fail("Show one pending request with both decision buttons visible.");
            label = buttonLabel(target);
            if (NSProcessInfo.processInfo.systemUptime - start > 1.5 || !decisionLabel(label, approve))
                return fail("Request changed or expired.");
        } else {
            NSMutableArray *composers = [NSMutableArray array];
            if (!findComposers(window, NO, composers, 0)) return fail("Cannot identify a unique composer.");
            if (enter) {
                label = enterAction(app, composers.firstObject, &target);
                if (!label) return fail("Recording controls ambiguous or transcription in progress.");
            } else {
                if (composers.count != 1) return fail("Show one Agents chat composer.");
                NSMutableArray *buttons = [NSMutableArray array];
                findButtons(composers.firstObject, labels, buttons, 0);
                if (buttons.count != 1) return fail("No unique enabled composer action. Check the draft or recording.");
                target = buttons.firstObject;
                label = attr(target, @"AXDescription");
                if (!label || ![labels containsObject:label]) return fail("Composer action changed.");
            }
        }
        if (!enter && !visibleButton(app, target)) return fail("Button not visible.");
        if (![attr(app, @"AXFrontmost") boolValue] || ![window isEqual:attr(app, @"AXFocusedWindow")])
            return fail("Focus changed.");
        if (enter && (![focused isEqual:attr(app, @"AXFocusedUIElement")] || inspectionFailed ||
                      NSProcessInfo.processInfo.systemUptime - start > 1.5))
            return fail("Enter focus changed or inspection expired.");
        if (target && (![attr(target, @"AXEnabled") boolValue] ||
            ![label isEqual:(decision ? buttonLabel(target) : composerLabel(target))]))
            return fail("Button changed.");
        if (target && !check && AXUIElementPerformAction((__bridge AX)target, kAXPressAction) != kAXErrorSuccess)
            return fail("Devin did not accept the button press.");
        puts(label.UTF8String);
        return 0;
    }
}
#endif
